from collections import deque

from rich.console import Console, ConsoleOptions, RenderResult
from rich.text import Text
from rich.measure import Measurement

from app.config import Config


# I don't know how this works
# Better to not ask me questions about this
class Sparkline:
    BARS = "▁▂▃▄▅▆▇█"

    def __init__(
        self, data: deque, max_value: float = 100.0, style: str = Config.DEFAULT_STYLE
    ):
        """
        Args:
            data: Deque of numeric values to plot
            max_value: Maximum value for normalization
            style: Rich style to apply to the sparkline
        """
        self.data = data
        self.max_value = max_value
        self.style = style

    def __rich_console__(
        self, console: Console, options: ConsoleOptions
    ) -> RenderResult:
        width = options.max_width
        height = options.height or 1

        if not self.data or width <= 0 or height <= 0:
            yield Text(
                " " * width if height == 1 else "\n".join([" " * width] * height)
            )
            return

        # Get most recent data points
        data_list = list(self.data)
        if len(data_list) >= width:
            sampled = data_list[-width:]
        else:
            sampled = [None] * (width - len(data_list)) + data_list

        if height == 1:
            yield Text(self._render_single_line(sampled, width), style=self.style)
        else:
            yield Text(
                self._render_multi_line(sampled, width, height), style=self.style
            )

    def _render_single_line(self, sampled: list, width: int) -> str:
        result = []
        for val in sampled:
            if val is None:
                result.append(" ")
            else:
                normalized = min(val / self.max_value, 1.0) if self.max_value > 0 else 0
                idx = int(normalized * (len(self.BARS) - 1))
                result.append(self.BARS[idx])
        return "".join(result)

    def _render_multi_line(self, sampled: list, width: int, height: int) -> str:
        lines = []
        for row in range(height):
            line = []
            threshold_low = (height - row - 1) / height
            threshold_high = (height - row) / height

            for val in sampled:
                if val is None:
                    line.append(" ")
                else:
                    normalized = (
                        min(val / self.max_value, 1.0) if self.max_value > 0 else 0
                    )

                    if normalized >= threshold_high:
                        line.append("█")
                    elif normalized >= threshold_low:
                        fraction = (normalized - threshold_low) / (
                            threshold_high - threshold_low
                        )
                        idx = int(fraction * (len(self.BARS) - 1))
                        line.append(self.BARS[idx])
                    else:
                        line.append(" ")

            lines.append("".join(line))

        return "\n".join(lines)

    def __rich_measure__(
        self, console: Console, options: ConsoleOptions
    ) -> Measurement:
        return Measurement(options.max_width, options.max_width)
