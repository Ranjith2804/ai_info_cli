from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Container
from rich.text import Text

from ..fetchers import format_number, infer_tool_category
from ..schema import Item
from ..widgets import SortableDataTable, TableColumn, render_sparkline


class GitHubView(Container):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.table = SortableDataTable(
            [
                TableColumn("repo", "REPO", lambda item: item.title.lower(), reverse=False, width=24),
                TableColumn("owner", "OWNER", lambda item: (item.author or "").lower(), reverse=False, width=14),
                TableColumn("stars", "STARS", lambda item: item.raw_signals.get("stars_total", 0), width=10),
                TableColumn("today", "TODAY", lambda item: item.raw_signals.get("stars_today", 0), width=8),
                TableColumn("forks", "FORKS", lambda item: item.raw_signals.get("forks", 0), width=8),
                TableColumn("language", "LANG", lambda item: item.raw_signals.get("language", ""), reverse=False, width=10),
                TableColumn("category", "CATEGORY", lambda item: infer_tool_category(item.title, item.description), reverse=False, width=10),
                TableColumn("trend", "TREND", lambda item: item.influence_score, width=12),
            ],
            self._row_builder,
            id="github-table",
        )

    def compose(self) -> ComposeResult:
        yield self.table

    def set_data(self, items: list[Item]) -> None:
        self.table.set_items(items)

    def apply_search(self, query: str) -> None:
        self.table.apply_search(query)

    def cycle_sort(self) -> str:
        return self.table.cycle_sort()

    def move_down(self) -> None:
        self.table.move_down()

    def move_up(self) -> None:
        self.table.move_up()

    def selected_item(self) -> Item | None:
        return self.table.current_item()

    def _row_builder(self, item: Item, _: int) -> list[object]:
        stars_today = int(item.raw_signals.get("stars_today", 0) or 0)
        today_style = "#10B981" if stars_today > 500 else "#F59E0B" if stars_today >= 100 else "#E2E8F0"
        trend_points = [point["score"] for point in item.score_history] or item.raw_signals.get("trend_points", [])
        return [
            Text(item.title[:30]),
            item.author or "-",
            format_number(item.raw_signals.get("stars_total")),
            Text(format_number(stars_today), style=today_style),
            format_number(item.raw_signals.get("forks")),
            item.raw_signals.get("language", "-"),
            infer_tool_category(item.title, item.description),
            Text(render_sparkline(trend_points[-7:]), style="#10B981"),
        ]
