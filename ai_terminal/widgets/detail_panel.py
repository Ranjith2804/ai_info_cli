from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.widgets import Static


class DetailPanel(Vertical):
    def compose(self) -> ComposeResult:
        yield Static("", id="detail-title")
        yield Static("", id="detail-body")

    def set_content(self, title: str, body) -> None:
        self.query_one("#detail-title", Static).update(title)
        self.query_one("#detail-body", Static).update(body)
        self.remove_class("-hidden")

    def close_panel(self) -> None:
        self.add_class("-hidden")

    @property
    def is_open(self) -> bool:
        return not self.has_class("-hidden")

