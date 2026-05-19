from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Input, Static


class SearchBar(Horizontal):
    def compose(self) -> ComposeResult:
        yield Static("/ search", classes="search-label")
        yield Input(placeholder="Filter active tab...", id="search-input")

    def open(self) -> None:
        self.remove_class("-hidden")
        search_input = self.query_one("#search-input", Input)
        search_input.value = ""
        search_input.focus()

    def close(self) -> None:
        self.add_class("-hidden")
        self.screen.set_focus(None)

    @property
    def is_open(self) -> bool:
        return not self.has_class("-hidden")

    def query_value(self) -> str:
        return self.query_one("#search-input", Input).value
