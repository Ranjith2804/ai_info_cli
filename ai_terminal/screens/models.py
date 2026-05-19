from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Container
from rich.text import Text

from ..schema import Item
from ..service import item_api, item_benchmark, item_company, item_context, item_license
from ..widgets import SortableDataTable, TableColumn


class ModelsView(Container):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.table = SortableDataTable(
            [
                TableColumn("model", "MODEL", lambda item: item.title.lower(), reverse=False, width=24),
                TableColumn("company", "COMPANY", lambda item: item_company(item).lower(), reverse=False, width=14),
                TableColumn("released", "RELEASED", lambda item: item.date, width=12),
                TableColumn("context", "CONTEXT", lambda item: item_context(item), reverse=False, width=10),
                TableColumn("benchmark", "BENCH", lambda item: item_benchmark(item), reverse=False, width=12),
                TableColumn("score", "SCORE", lambda item: item.influence_score, width=8),
                TableColumn("delta", "D7", lambda item: item.score_delta_7d, width=8),
                TableColumn("api", "API", lambda item: item_api(item), reverse=False, width=10),
                TableColumn("license", "LICENSE", lambda item: item_license(item), reverse=False, width=12),
            ],
            self._row_builder,
            id="models-table",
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
        delta_style = "#10B981" if item.score_delta_7d >= 0 else "#EF4444"
        return [
            Text(item.title[:32], style="#06B6D4"),
            item_company(item),
            item.date.strftime("%Y-%m-%d"),
            item_context(item),
            item_benchmark(item),
            Text(f"{item.influence_score:>6.1f}"),
            Text(f"{item.score_delta_7d:+.1f}", style=delta_style),
            item_api(item),
            item_license(item),
        ]

