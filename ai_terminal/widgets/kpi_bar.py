from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Static
from rich.text import Text

from ..schema import KPI


KPI_STYLES = {
    "green": "#10B981",
    "red": "#EF4444",
    "amber": "#F59E0B",
    "cyan": "#06B6D4",
    "dim": "#6B7280",
}


class KPIBar(Horizontal):
    def compose(self) -> ComposeResult:
        for index in range(4):
            yield Static(id=f"kpi-{index}", classes="kpi-cell")

    def set_kpis(self, kpis: list[KPI]) -> None:
        for index in range(4):
            widget = self.query_one(f"#kpi-{index}", Static)
            if index >= len(kpis):
                widget.update("")
                continue
            kpi = kpis[index]
            label = Text(f"{kpi.label}: ", style="#6B7280")
            value = Text(kpi.value, style=KPI_STYLES.get(kpi.tone, "#E2E8F0"), no_wrap=True)
            label.append_text(value)
            widget.update(label)

