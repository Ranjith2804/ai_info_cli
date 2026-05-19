from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from textual.coordinate import Coordinate
from textual.widgets import DataTable

from ..schema import Item


@dataclass(slots=True)
class TableColumn:
    key: str
    label: str
    sort_key: Callable[[Item], Any]
    reverse: bool = True
    width: int | None = None


class SortableDataTable(DataTable):
    def __init__(
        self,
        columns: list[TableColumn],
        row_builder: Callable[[Item, int], list[object]],
        *,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id, cursor_type="row", zebra_stripes=False)
        self.columns_spec = columns
        self.row_builder = row_builder
        self.sort_index = 0
        self.items: list[Item] = []
        self.visible_items: list[Item] = []
        self.search_query = ""
        for column in columns:
            self.add_column(column.label, width=column.width)

    def set_items(self, items: list[Item]) -> None:
        self.items = list(items)
        self._rebuild()

    def apply_search(self, query: str) -> None:
        self.search_query = query.strip().lower()
        self._rebuild()

    def cycle_sort(self) -> str:
        self.sort_index = (self.sort_index + 1) % len(self.columns_spec)
        self._rebuild()
        return self.columns_spec[self.sort_index].label

    def current_item(self) -> Item | None:
        if not self.visible_items:
            return None
        row = max(0, min(self.cursor_row, len(self.visible_items) - 1))
        return self.visible_items[row]

    def move_down(self) -> None:
        if self.visible_items:
            self.action_cursor_down()

    def move_up(self) -> None:
        if self.visible_items:
            self.action_cursor_up()

    def _rebuild(self) -> None:
        column = self.columns_spec[self.sort_index]
        items = self.items
        if self.search_query:
            items = [
                item
                for item in items
                if self.search_query in f"{item.title} {item.description} {' '.join(item.tags)}".lower()
            ]
        self.visible_items = sorted(items, key=column.sort_key, reverse=column.reverse)
        self.clear(columns=False)
        if not self.visible_items:
            self.add_row(*(["-"] * len(self.columns_spec)))
            self.cursor_coordinate = Coordinate(0, 0)
            return
        for index, item in enumerate(self.visible_items):
            self.add_row(*self.row_builder(item, index))
        self.cursor_coordinate = Coordinate(0, 0)
