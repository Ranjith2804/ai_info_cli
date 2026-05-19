from __future__ import annotations

from urllib.parse import urlparse

from textual.app import ComposeResult
from textual.containers import Container
from rich.text import Text

from ..schema import Item, relative_age
from ..widgets import SortableDataTable, TableColumn


SOURCE_FILTERS = {
    "all": None,
    "hn": "hn",
    "reddit": "reddit",
    "blog": "blog",
    "x": "x",
}
SOURCE_ICONS = {
    "hn": "[HN]",
    "reddit": "[RDT]",
    "blog": "[BLOG]",
    "x": "[X]",
}


class NewsView(Container):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.all_items: list[Item] = []
        self.source_filter = "all"
        self.search_query = ""
        self.table = SortableDataTable(
            [
                TableColumn("source", "SOURCE", lambda item: item.source, reverse=False, width=8),
                TableColumn("title", "TITLE", lambda item: item.title.lower(), reverse=False, width=50),
                TableColumn("score", "SCORE", lambda item: self._item_score(item), width=8),
                TableColumn("comments", "COMMENTS", lambda item: item.raw_signals.get("comment_count", 0), width=10),
                TableColumn("age", "AGE", lambda item: item.date, width=10),
                TableColumn("domain", "DOMAIN", lambda item: self._domain(item.source_url), reverse=False, width=20),
            ],
            self._row_builder,
            id="news-table",
        )

    def compose(self) -> ComposeResult:
        yield self.table

    def set_data(self, items: list[Item]) -> None:
        self.all_items = items
        self._refresh_table()

    def apply_search(self, query: str) -> None:
        self.search_query = query
        self._refresh_table()

    def cycle_sort(self) -> str:
        return self.table.cycle_sort()

    def move_down(self) -> None:
        self.table.move_down()

    def move_up(self) -> None:
        self.table.move_up()

    def selected_item(self) -> Item | None:
        return self.table.current_item()

    def set_source_filter(self, source_key: str) -> None:
        if source_key in SOURCE_FILTERS:
            self.source_filter = source_key
            self._refresh_table()

    def _refresh_table(self) -> None:
        source = SOURCE_FILTERS[self.source_filter]
        items = [item for item in self.all_items if source is None or item.source == source]
        self.table.set_items(items)
        if self.search_query:
            self.table.apply_search(self.search_query)

    def _row_builder(self, item: Item, _: int) -> list[object]:
        return [
            Text(SOURCE_ICONS.get(item.source, f"[{item.source.upper()}]"), style="#06B6D4"),
            item.title[:82],
            Text(str(self._item_score(item))),
            Text(str(item.raw_signals.get("comment_count", 0))),
            Text(relative_age(item.date), style="#6B7280"),
            self._domain(item.source_url),
        ]

    def _item_score(self, item: Item) -> int:
        return int(
            item.raw_signals.get("hn_score", 0)
            or item.raw_signals.get("reddit_score", 0)
            or round(item.influence_score)
        )

    def _domain(self, url: str) -> str:
        return urlparse(url).netloc.replace("www.", "") if url else "-"
