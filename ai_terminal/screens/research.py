from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Container
from rich.text import Text

from ..schema import Item
from ..widgets import SortableDataTable, TableColumn


def research_signal(item: Item) -> tuple[str, str]:
    comments = float(item.raw_signals.get("comment_count", 0) or 0)
    if item.influence_score >= 70:
        return "BREAKTHROUGH", "#10B981"
    if comments >= 40 or item.score_delta_7d < 0:
        return "CONTROVERSIAL", "#EF4444"
    return "INCREMENTAL", "#6B7280"


class ResearchView(Container):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.table = SortableDataTable(
            [
                TableColumn("title", "TITLE", lambda item: item.title.lower(), reverse=False, width=42),
                TableColumn("author", "FIRST AUTHOR", lambda item: (item.author or "").lower(), reverse=False, width=18),
                TableColumn("venue", "VENUE", lambda item: item.raw_signals.get("venue", "arXiv"), reverse=False, width=10),
                TableColumn("date", "DATE", lambda item: item.date, width=12),
                TableColumn("citations", "CIT", lambda item: item.raw_signals.get("citations", 0), width=6),
                TableColumn("hn", "HN", lambda item: item.raw_signals.get("hn_score", 0), width=6),
                TableColumn("signal", "SIGNAL", lambda item: research_signal(item)[0], reverse=False, width=16),
                TableColumn("arxiv", "ARXIV ID", lambda item: item.raw_signals.get("arxiv_id", ""), reverse=False, width=14),
            ],
            self._row_builder,
            id="research-table",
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
        label, color = research_signal(item)
        authors = item.raw_signals.get("authors", [])
        return [
            item.title[:72],
            authors[0] if authors else (item.author or "-"),
            item.raw_signals.get("venue", "arXiv"),
            item.date.strftime("%Y-%m-%d"),
            str(item.raw_signals.get("citations", 0)),
            str(item.raw_signals.get("hn_score", 0)),
            Text(label, style=color),
            item.raw_signals.get("arxiv_id", "-"),
        ]
