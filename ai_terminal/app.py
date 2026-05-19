from __future__ import annotations

from datetime import datetime
import asyncio

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container
from textual.widgets import ContentSwitcher, Input, Static

from . import __version__
from .config import AppConfig
from .fetchers import format_number, infer_tool_category
from .schema import DashboardSnapshot, Item, relative_age
from .scheduler import RefreshScheduler
from .screens import GitHubView, ModelsView, NewsView, OverviewView, ResearchView, ToolsView
from .service import AITerminalService, item_api, item_benchmark, item_company, item_context, item_license
from .widgets import DetailPanel, KPIBar, SearchBar, render_sparkline


TAB_ORDER = [
    ("overview", "OVERVIEW"),
    ("models", "MODELS"),
    ("research", "RESEARCH"),
    ("tools", "TOOLS"),
    ("github", "GH"),
    ("news", "NEWS"),
]

HELP_TEXT = """KEYBINDINGS

1-6        Switch tabs
j / k      Move selection down / up
Enter      Open detail panel
Escape     Close detail panel or overlay
/          Search active tab
r          Refresh all sources
s          Cycle sort column or tool sort
f          Open time-window filter
Tab        Cycle tool category filter
h/d/x/b/a  Filter News by HN / Reddit / X / Blogs / All
?          Toggle help
q          Quit
"""


class AITerminalApp(App):
    CSS = """
    Screen {
        layers: base overlay;
        layout: vertical;
        background: #0B0F19;
        color: #E2E8F0;
    }

    #app-header, #tab-bar, #app-footer {
        height: 1;
        padding: 0 1;
        background: #0B0F19;
        color: #E2E8F0;
        border-bottom: solid #1E2A3A;
    }

    #app-footer {
        border-top: solid #1E2A3A;
        border-bottom: none;
        color: #6B7280;
    }

    KPIBar {
        height: 3;
        border-bottom: solid #1E2A3A;
    }

    .kpi-cell {
        width: 1fr;
        padding: 1 1 0 1;
        border-right: solid #1E2A3A;
    }

    #body-shell {
        height: 1fr;
        layout: horizontal;
    }

    #content {
        width: 1fr;
        height: 1fr;
    }

    DataTable {
        width: 1fr;
        height: 1fr;
        border: solid #1E2A3A;
        background: #0B0F19;
    }

    OverviewView {
        width: 1fr;
        height: 1fr;
    }

    #overview-table {
        width: 7fr;
    }

    #overview-side {
        width: 3fr;
        min-width: 34;
        margin-left: 1;
        padding: 1;
        border: solid #1E2A3A;
        background: #0F172A;
    }

    .panel-title {
        color: #6B7280;
        padding-bottom: 1;
    }

    #detail-panel {
        width: 42;
        min-width: 42;
        height: 1fr;
        border-left: solid #1E2A3A;
        padding: 1;
        background: #111827;
    }

    #detail-panel.-hidden {
        display: none;
    }

    #detail-title {
        color: #06B6D4;
        text-style: bold;
        padding-bottom: 1;
    }

    #detail-body {
        color: #E2E8F0;
    }

    #tools-filter-bar {
        height: 1;
        padding: 0 1;
        color: #6B7280;
    }

    #tools-grid {
        height: 1fr;
        padding: 1;
        border: solid #1E2A3A;
        background: #0F172A;
    }

    .overlay {
        layer: overlay;
        overlay: screen;
        background: #111827;
        border: solid #1E2A3A;
        padding: 1 2;
    }

    .overlay.-hidden {
        display: none;
    }

    #search-overlay {
        width: 72;
        height: 3;
    }

    #help-overlay, #filter-overlay {
        width: 72;
        height: auto;
    }

    #search-overlay Input {
        width: 1fr;
        border: tall #06B6D4;
        background: #0B0F19;
        color: #E2E8F0;
    }

    .search-label {
        width: 10;
        color: #06B6D4;
        padding-top: 1;
    }
    """

    BINDINGS = [
        Binding("1", "tab_one", show=False),
        Binding("2", "tab_two", show=False),
        Binding("3", "tab_three", show=False),
        Binding("4", "tab_four", show=False),
        Binding("5", "tab_five", show=False),
        Binding("6", "tab_six", show=False),
        Binding("j", "move_down", show=False),
        Binding("k", "move_up", show=False),
        Binding("enter", "open_detail", show=False),
        Binding("escape", "dismiss_overlay", show=False),
        Binding("/", "open_search", show=False),
        Binding("r", "refresh_data", show=False),
        Binding("s", "cycle_sort", show=False),
        Binding("f", "open_filter", show=False),
        Binding("tab", "tool_filter", show=False),
        Binding("h", "news_hn", show=False),
        Binding("d", "news_reddit", show=False),
        Binding("x", "news_x", show=False),
        Binding("b", "news_blog", show=False),
        Binding("a", "news_all", show=False),
        Binding("?", "toggle_help", show=False),
        Binding("q", "quit", show=False),
    ]

    def __init__(self, config: AppConfig, *, watch_mode: bool = False) -> None:
        super().__init__()
        self.config = config
        self.watch_mode = watch_mode
        self.service = AITerminalService(config)
        self.scheduler = RefreshScheduler(self.service)
        self.active_tab = "overview"
        self.time_window = config.general.default_time_window
        self.snapshot: DashboardSnapshot | None = None
        self.status_message = "idle"

    def compose(self) -> ComposeResult:
        yield Static(id="app-header")
        yield KPIBar(id="kpi-bar")
        yield Static(id="tab-bar")
        with Container(id="body-shell"):
            with ContentSwitcher(initial="overview", id="content"):
                yield OverviewView(id="overview")
                yield ModelsView(id="models")
                yield ResearchView(id="research")
                yield ToolsView(id="tools")
                yield GitHubView(id="github")
                yield NewsView(id="news")
            yield DetailPanel(id="detail-panel", classes="-hidden")
        yield SearchBar(id="search-overlay", classes="overlay -hidden")
        yield Static(HELP_TEXT, id="help-overlay", classes="overlay -hidden")
        yield Static("", id="filter-overlay", classes="overlay -hidden")
        yield Static(id="app-footer")

    async def on_mount(self) -> None:
        await self.service.initialize()
        await self.reload_snapshot()
        self.set_interval(1, self._update_header_footer)
        asyncio.create_task(self._startup_tasks())

    async def _startup_tasks(self) -> None:
        if self.watch_mode:
            self.scheduler.start(self._on_source_update)
        await self._refresh(force=False)

    async def reload_snapshot(self) -> None:
        snapshot = await self.service.load_snapshot(self.time_window)
        self.snapshot = snapshot
        self.query_one("#kpi-bar", KPIBar).set_kpis(snapshot.kpis)
        self.query_one("#overview", OverviewView).set_data(
            snapshot.overview,
            snapshot.landscape_summary,
            snapshot.activity_series,
        )
        self.query_one("#models", ModelsView).set_data(snapshot.models)
        self.query_one("#research", ResearchView).set_data(snapshot.research)
        self.query_one("#tools", ToolsView).set_data(snapshot.tools)
        self.query_one("#github", GitHubView).set_data(snapshot.github)
        self.query_one("#news", NewsView).set_data(snapshot.news)
        self._render_tab_bar()
        self._update_header_footer()

    async def _on_source_update(self, _: str, __: list[Item]) -> None:
        await self.reload_snapshot()

    async def _refresh(self, *, force: bool) -> None:
        self.status_message = "refreshing"
        self._update_header_footer()
        await self.service.refresh(force=force, on_source_update=self._on_source_update)
        await self.reload_snapshot()
        self.status_message = "idle"
        self._update_header_footer()

    def _update_header_footer(self) -> None:
        if self.snapshot is None:
            return
        statuses = self.snapshot.statuses
        header = Text(f"AI TERMINAL v{__version__}    ", style="#E2E8F0")
        header.append("[sources: ", style="#6B7280")
        source_labels = [("github", "GH"), ("hn", "HN"), ("arxiv", "arXiv"), ("reddit", "RDT"), ("blogs", "BLOG")]
        for index, (key, label) in enumerate(source_labels):
            status = statuses.get(key)
            if status is None or not status.enabled:
                tone = "#6B7280"
                marker = "-"
            elif status.last_error:
                tone = "#EF4444"
                marker = "x"
            elif status.last_fetched_at:
                tone = "#10B981"
                marker = "✓"
            else:
                tone = "#F59E0B"
                marker = "…"
            header.append(f"{label} {marker}", style=tone)
            if index < len(source_labels) - 1:
                header.append("  ", style="#6B7280")
        header.append("]    ", style="#6B7280")
        header.append(datetime.now().strftime("%H:%M:%S"), style="#E2E8F0")
        self.query_one("#app-header", Static).update(header)

        last_sync = self.snapshot.last_sync.strftime("%Y-%m-%d %H:%M:%S") if self.snapshot.last_sync else "never"
        footer = (
            f"/ search   r refresh   s sort   f window   tab tools   h/d/x/b/a news   ? help   q quit"
            f"     window: {self.time_window}   status: {self.status_message}   last sync: {last_sync}"
        )
        self.query_one("#app-footer", Static).update(footer)

    def _render_tab_bar(self) -> None:
        text = Text()
        for index, (tab_id, label) in enumerate(TAB_ORDER, start=1):
            style = "#06B6D4" if tab_id == self.active_tab else "#6B7280"
            text.append(f"[{index}]{label}", style=style)
            text.append("  ", style="#6B7280")
        self.query_one("#tab-bar", Static).update(text)
        self.query_one("#content", ContentSwitcher).current = self.active_tab

    def _active_view(self):
        return self.query_one(f"#{self.active_tab}")

    async def action_refresh_data(self) -> None:
        asyncio.create_task(self._refresh(force=True))

    def action_open_search(self) -> None:
        self.query_one("#search-overlay", SearchBar).open()

    def action_cycle_sort(self) -> None:
        active = self._active_view()
        if hasattr(active, "cycle_sort"):
            label = active.cycle_sort()
            self.status_message = f"sort:{label.lower()}"
            self._update_header_footer()

    def action_move_down(self) -> None:
        active = self._active_view()
        if hasattr(active, "move_down"):
            active.move_down()

    def action_move_up(self) -> None:
        active = self._active_view()
        if hasattr(active, "move_up"):
            active.move_up()

    async def action_open_detail(self) -> None:
        active = self._active_view()
        if not hasattr(active, "selected_item"):
            return
        item = active.selected_item()
        if not item:
            return
        body = await self._build_detail_body(item)
        self.query_one("#detail-panel", DetailPanel).set_content(item.title, body)

    def action_dismiss_overlay(self) -> None:
        detail = self.query_one("#detail-panel", DetailPanel)
        search = self.query_one("#search-overlay", SearchBar)
        help_overlay = self.query_one("#help-overlay", Static)
        filter_overlay = self.query_one("#filter-overlay", Static)
        if detail.is_open:
            detail.close_panel()
        elif search.is_open:
            search.close()
        elif not help_overlay.has_class("-hidden"):
            help_overlay.add_class("-hidden")
        elif not filter_overlay.has_class("-hidden"):
            filter_overlay.add_class("-hidden")

    def action_toggle_help(self) -> None:
        widget = self.query_one("#help-overlay", Static)
        if widget.has_class("-hidden"):
            widget.remove_class("-hidden")
        else:
            widget.add_class("-hidden")

    def action_open_filter(self) -> None:
        widget = self.query_one("#filter-overlay", Static)
        widget.update(
            f"TIME WINDOW\n\n1  24h\n2  7d\n3  30d\n\nCurrent: {self.time_window}\nPress Escape to close."
        )
        widget.remove_class("-hidden")

    def action_tool_filter(self) -> None:
        if self.active_tab != "tools":
            return
        label = self.query_one("#tools", ToolsView).cycle_filter()
        self.status_message = f"tools:{label.lower()}"
        self._update_header_footer()

    def action_news_hn(self) -> None:
        self._set_news_filter("hn")

    def action_news_reddit(self) -> None:
        self._set_news_filter("reddit")

    def action_news_x(self) -> None:
        self._set_news_filter("x")

    def action_news_blog(self) -> None:
        self._set_news_filter("blog")

    def action_news_all(self) -> None:
        self._set_news_filter("all")

    def _set_news_filter(self, source: str) -> None:
        if self.active_tab != "news":
            return
        self.query_one("#news", NewsView).set_source_filter(source)
        self.status_message = f"news:{source}"
        self._update_header_footer()

    def action_tab_one(self) -> None:
        if not self._apply_filter_shortcut("24h"):
            self._switch_tab("overview")

    def action_tab_two(self) -> None:
        if not self._apply_filter_shortcut("7d"):
            self._switch_tab("models")

    def action_tab_three(self) -> None:
        if not self._apply_filter_shortcut("30d"):
            self._switch_tab("research")

    def action_tab_four(self) -> None:
        self._switch_tab("tools")

    def action_tab_five(self) -> None:
        self._switch_tab("github")

    def action_tab_six(self) -> None:
        self._switch_tab("news")

    def _apply_filter_shortcut(self, window: str) -> bool:
        widget = self.query_one("#filter-overlay", Static)
        if widget.has_class("-hidden"):
            return False
        widget.add_class("-hidden")
        self.time_window = window
        asyncio.create_task(self.reload_snapshot())
        return True

    def _switch_tab(self, tab_id: str) -> None:
        self.active_tab = tab_id
        self._render_tab_bar()

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "search-input":
            return
        active = self._active_view()
        if hasattr(active, "apply_search"):
            active.apply_search(event.value)
        self.query_one("#search-overlay", SearchBar).close()

    async def _build_detail_body(self, item: Item) -> str:
        related = await self.service.related_threads(item, limit=3)
        related_lines = "\n".join(
            f"- {thread.title} ({thread.source.upper()} {thread.influence_score:.0f})"
            for thread in related
        ) or "- none cached"
        summary = item.summary or item.description or "No cached description."
        if self.active_tab == "models":
            return (
                f"Description\n{summary}\n\n"
                f"Benchmark Breakdown\nPrimary benchmark: {item_benchmark(item)}\n"
                f"Context window: {item_context(item)}\n"
                f"Company: {item_company(item)}\n\n"
                f"API / Pricing\nAPI available: {item_api(item)}\nPricing: unavailable in cached source data\n"
                f"License: {item_license(item)}\n\n"
                f"Source URL\n{item.source_url}\n\n"
                f"Related Threads\n{related_lines}"
            )
        if self.active_tab == "research":
            abstract = "\n".join((item.description or "").splitlines()[:5]) or summary
            return (
                f"Abstract\n{abstract}\n\n"
                f"Key Contribution\n{summary}\n\n"
                f"Metadata\narXiv ID: {item.raw_signals.get('arxiv_id', '-')}\n"
                f"Venue: {item.raw_signals.get('venue', 'arXiv')}\n"
                f"Link: {item.source_url}\n\n"
                f"Related Discussion\n{related_lines}"
            )
        if self.active_tab == "github":
            trend_points = [point["score"] for point in item.score_history] or item.raw_signals.get("trend_points", [])
            return (
                f"Repo\n{item.description or 'No description cached.'}\n\n"
                f"README Excerpt\n{(item.description or '-')[:200]}\n\n"
                f"Stats\nContributors: {item.raw_signals.get('contributors', 'n/a')}\n"
                f"Open issues: {item.raw_signals.get('open_issues', 'n/a')}\n"
                f"Last commit: {relative_age(item.date)}\n"
                f"Stars: {format_number(item.raw_signals.get('stars_total'))}\n"
                f"Today: {format_number(item.raw_signals.get('stars_today'))}\n\n"
                f"Star Growth\n{render_sparkline(trend_points[-7:])}\n\n"
                f"URL\n{item.source_url}"
            )
        if self.active_tab == "news":
            return (
                f"Summary\n{summary}\n\n"
                f"Title / URL\n{item.title}\n{item.source_url}\n\n"
                f"Stats\nScore: {int(item.raw_signals.get('hn_score', 0) or item.raw_signals.get('reddit_score', 0) or item.influence_score)}\n"
                f"Comments: {item.raw_signals.get('comment_count', 0)}\n"
                f"Age: {relative_age(item.date)}\n"
                f"Author: {item.author or '-'}\n\n"
                f"Top Comments\nComment preview is not cached for this source.\n\n"
                f"Related Threads\n{related_lines}"
            )
        if self.active_tab == "tools":
            return (
                f"Tool\n{summary}\n\n"
                f"Category\n{infer_tool_category(item.title, item.description)}\n\n"
                f"Metrics\nStars: {format_number(item.raw_signals.get('stars_total'))}\n"
                f"Score: {item.influence_score:.1f}\n"
                f"D7: {item.score_delta_7d:+.1f}\n\n"
                f"URL\n{item.source_url}\n\n"
                f"Related Threads\n{related_lines}"
            )
        return (
            f"Description\n{summary}\n\n"
            f"Source\n{item.source.upper()}  {item.source_url}\n\n"
            f"Score\n{item.influence_score:.1f} ({item.score_delta_7d:+.1f} d7)\n\n"
            f"Related Threads\n{related_lines}"
        )
