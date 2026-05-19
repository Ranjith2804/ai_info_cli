from __future__ import annotations

from textual.widgets import Static
from rich.text import Text


SPARK_BARS = "▁▂▃▄▅▆▇█"


def render_sparkline(values: list[float] | list[int]) -> str:
    if not values:
        return " " * 8
    minimum = min(values)
    maximum = max(values)
    if maximum == minimum:
        return SPARK_BARS[0] * len(values)
    spread = maximum - minimum
    chars: list[str] = []
    for value in values:
        index = int(((float(value) - minimum) / spread) * (len(SPARK_BARS) - 1))
        chars.append(SPARK_BARS[index])
    return "".join(chars)


class SparklineWidget(Static):
    def set_values(self, values: list[float] | list[int], style: str = "#06B6D4") -> None:
        self.update(Text(render_sparkline(values), style=style))

