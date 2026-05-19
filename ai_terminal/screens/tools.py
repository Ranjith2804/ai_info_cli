from __future__ import annotations

from rich.columns import Columns
from rich.panel import Panel
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.widgets import Static

from ..fetchers import format_number, infer_tool_category
from ..schema import Item


FILTERS = ["ALL", "LLM", "AGENTS", "INFRA", "EVAL", "SEARCH"]
SORTS = ["score", "stars", "delta"]


class ToolsView(Vertical):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.items: list[Item] = []
        self.filtered_items: list[Item] = []
        self.filter_index = 0
        self.sort_index = 0
        self.search_query = ""
        self.selection_index = 0

    def compose(self) -> ComposeResult:
        yield Static("", id="tools-filter-bar")
        yield Static("", id="tools-grid", classes="panel")

    def set_data(self, items: list[Item]) -> None:
        self.items = items
        self._render()

    def cycle_filter(self) -> str:
        self.filter_index = (self.filter_index + 1) % len(FILTERS)
        self.selection_index = 0
        self._render()
        return FILTERS[self.filter_index]

    def apply_search(self, query: str) -> None:
        self.search_query = query.strip().lower()
        self.selection_index = 0
        self._render()

    def cycle_sort(self) -> str:
        self.sort_index = (self.sort_index + 1) % len(SORTS)
        self.selection_index = 0
        self._render()
        return SORTS[self.sort_index].upper()

    def move_down(self) -> None:
        if self.filtered_items:
            self.selection_index = min(self.selection_index + 1, len(self.filtered_items) - 1)
            self._render()

    def move_up(self) -> None:
        if self.filtered_items:
            self.selection_index = max(self.selection_index - 1, 0)
            self._render()

    def selected_item(self) -> Item | None:
        if not self.filtered_items:
            return None
        return self.filtered_items[self.selection_index]

    def _render(self) -> None:
        active_filter = FILTERS[self.filter_index]
        filter_text = []
        for label in FILTERS:
            style = "#06B6D4" if label == active_filter else "#6B7280"
            filter_text.append(f"[{style}]{label}[/]")
        self.query_one("#tools-filter-bar", Static).update("  ".join(filter_text))
        items = list(self.items)
        if active_filter != "ALL":
            items = [
                item
                for item in items
                if infer_tool_category(item.title, item.description) == active_filter
                or active_filter in item.tags
            ]
        if self.search_query:
            items = [
                item
                for item in items
                if self.search_query in f"{item.title} {item.description} {' '.join(item.tags)}".lower()
            ]
        sort_key = SORTS[self.sort_index]
        if sort_key == "stars":
            items.sort(key=lambda item: item.raw_signals.get("stars_total", 0), reverse=True)
        elif sort_key == "delta":
            items.sort(key=lambda item: item.score_delta_7d, reverse=True)
        else:
            items.sort(key=lambda item: item.influence_score, reverse=True)
        self.filtered_items = items
        if self.selection_index >= len(items):
            self.selection_index = max(0, len(items) - 1)
        if not items:
            self.query_one("#tools-grid", Static).update("No tools match the current filter.")
            return
        panels = []
        for index, item in enumerate(items[:20]):
            panels.append(self._tool_panel(item, selected=index == self.selection_index))
        self.query_one("#tools-grid", Static).update(Columns(panels, equal=True, expand=True))

    def _tool_panel(self, item: Item, *, selected: bool) -> Panel:
        category = infer_tool_category(item.title, item.description)
        stars = format_number(item.raw_signals.get("stars_total"))
        downloads = item.raw_signals.get("downloads_weekly", "n/a")
        delta = item.score_delta_7d
        if delta > 3:
            traction = ("▲ RISING", "#10B981")
        elif delta < -3:
            traction = ("▼ FALLING", "#EF4444")
        else:
            traction = ("◆ STABLE", "#F59E0B")
        body = Text()
        body.append(f"{item.title} ", style="bold #E2E8F0")
        body.append(f"[{category}]\n", style="#06B6D4")
        body.append(f"{(item.summary or item.description or '-').strip()[:110]}\n", style="#E2E8F0")
        body.append(f"Stars: {stars}  Downloads/wk: {downloads}  Score: {item.influence_score:.0f}  D: {delta:+.0f}\n", style="#E2E8F0")
        body.append(f"Traction: {traction[0]}", style=traction[1])
        return Panel(
            body,
            border_style="#06B6D4" if selected else "#1E2A3A",
            padding=(0, 1),
        )

