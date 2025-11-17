from collections import deque

from rich.console import Console, ConsoleOptions, RenderResult
from rich.measure import Measurement
from rich.text import Text

from app.config import DEFAULT_STYLE


# I don't know how this works
# Better to not ask me questions about this
class Sparkline:
    __slots__ = ("_inv_max_value", "data", "max_value", "style")

    BARS = "▁▂▃▄▅▆▇█"

    def __init__(
        self,
        data: deque,
        max_value: float = 100.0,  # max val for normalisation
        style: str = DEFAULT_STYLE,
    ):
        self.data = data
        self.max_value = max_value
        self.style = style
        self._inv_max_value = 1.0 / max_value if max_value > 0 else 0.0

    def __rich_console__(
        self,
        console: Console,
        options: ConsoleOptions,
    ) -> RenderResult:
        width = options.max_width
        height = options.height or 1

        if not self.data or width <= 0 or height <= 0:
            yield Text(
                " " * width if height == 1 else "\n".join([" " * width] * height),
            )
            return

        data_len = len(self.data)
        if data_len >= width:
            sampled = list(self.data)[-width:]
        else:
            sampled = [None] * (width - data_len) + list(self.data)

        if height == 1:
            yield Text(self._render_single_line(sampled), style=self.style)
        else:
            yield Text(
                self._render_multi_line(sampled, height, width),
                style=self.style,
            )

    def _render_single_line(self, sampled: list) -> str:
        bars = self.BARS
        bars_len_minus_one = len(bars) - 1
        inv_max = self._inv_max_value

        result = []
        for val in sampled:
            if val is None:
                result.append(" ")
            else:
                normalized = min(val * inv_max, 1.0) if inv_max > 0 else 0.0
                result.append(bars[int(normalized * bars_len_minus_one)])

        return "".join(result)

    def _render_multi_line(self, sampled: list, height: int, width: int) -> str:
        # Cache constants for better performance
        bars = self.BARS
        bars_len_minus_one = len(bars) - 1
        inv_max = self._inv_max_value
        space_char = " "
        full_block = "█"

        normalized_values = [
            None if val is None else min(val * inv_max, 1.0) if inv_max > 0 else 0.0 for val in sampled
        ]

        height_inv = 1.0 / height
        thresholds = [(height - row - 1) * height_inv for row in range(height)]
        threshold_highs = [(height - row) * height_inv for row in range(height)]

        lines = []
        for row in range(height):
            threshold_low = thresholds[row]
            threshold_high = threshold_highs[row]

            # Calculate threshold difference once per row
            delta = threshold_high - threshold_low
            threshold_diff_inv = 1.0 / delta if delta > 0 else 0.0

            line_chars = []
            for normalized in normalized_values:
                if normalized is None:
                    line_chars.append(space_char)
                elif normalized >= threshold_high:
                    line_chars.append(full_block)
                elif normalized >= threshold_low:
                    fraction = (normalized - threshold_low) * threshold_diff_inv
                    line_chars.append(bars[int(fraction * bars_len_minus_one)])
                else:
                    line_chars.append(space_char)

            lines.append("".join(line_chars))

        return "\n".join(lines)

    def __rich_measure__(
        self,
        console: Console,
        options: ConsoleOptions,
    ) -> Measurement:
        return Measurement(options.max_width, options.max_width)
