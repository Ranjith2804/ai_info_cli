from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Static
from rich.text import Text

from ..schema import Item, relative_age
from ..widgets import SortableDataTable, SparklineWidget, TableColumn


TYPE_STYLES = {
    "model": "#06B6D4",
    "paper": "#F59E0B",
    "tool": "#10B981",
    "repo": "#E2E8F0",
    "news": "#6B7280",
}


class OverviewView(Horizontal):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.table = SortableDataTable(
            [
                TableColumn("rank", "#", lambda item: item.influence_score, width=4),
                TableColumn("type", "TYPE", lambda item: item.type, reverse=False, width=8),
                TableColumn("title", "TITLE", lambda item: item.title.lower(), reverse=False, width=46),
                TableColumn("source", "SOURCE", lambda item: item.source, reverse=False, width=8),
                TableColumn("score", "SCORE", lambda item: item.influence_score, width=8),
                TableColumn("delta", "DELTA", lambda item: item.score_delta_7d, width=8),
                TableColumn("age", "AGE", lambda item: item.date, width=10),
            ],
            self._row_builder,
            id="overview-table",
        )

    def compose(self) -> ComposeResult:
        yield self.table
        with Vertical(id="overview-side", classes="panel"):
            yield Static("Landscape Summary", classes="panel-title")
            yield Static("", id="overview-summary")
            yield Static("AI Activity Index (30d)", classes="panel-title")
            yield SparklineWidget(id="overview-spark")

    def set_data(self, items: list[Item], summary: str, series: list[float]) -> None:
        self.table.set_items(items)
        self.query_one("#overview-summary", Static).update(summary)
        self.query_one("#overview-spark", SparklineWidget).set_values(series, "#10B981")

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

    def _row_builder(self, item: Item, index: int) -> list[object]:
        type_text = Text(item.type.upper(), style=TYPE_STYLES.get(item.type, "#E2E8F0"))
        delta_style = "#10B981" if item.score_delta_7d >= 0 else "#EF4444"
        return [
            Text(str(index + 1), style="#6B7280"),
            type_text,
            item.title[:76],
            item.source.upper(),
            Text(f"{item.influence_score:>6.1f}", style="#E2E8F0"),
            Text(f"{item.score_delta_7d:+.1f}", style=delta_style),
            Text(relative_age(item.date), style="#6B7280"),
        ]

