from collections import deque
from collections.abc import Sequence

from rich.console import Console, ConsoleOptions, RenderResult
from rich.measure import Measurement
from rich.text import Text

from app.config import DEFAULT_STYLE


# I don't know how this works
# Better to not ask me questions about this
class Sparkline:
    BARS = "▁▂▃▄▅▆▇█"
    FULL_BLOCK = BARS[-1]

    def __init__(
        self,
        data: deque[float],
        max_value: float = 100.0,
        style: str = DEFAULT_STYLE,
    ) -> None:
        self.data = data
        self.max_value = max_value
        self.style = style

    def __rich_console__(
        self,
        console: Console,
        options: ConsoleOptions,
    ) -> RenderResult:
        width = options.max_width
        height = options.height or 1

        # Handle empty or invalid dimensions
        if not self.data or width <= 0 or height <= 0:
            yield self._render_empty(width, height)
            return

        # Sample data to fit available width
        sampled = self._sample_data(width)

        content = (
            self._render_single_line(sampled)
            if height == 1
            else self._render_multi_line(sampled, height)
        )
        yield Text(content, style=self.style)

    def __rich_measure__(
        self,
        console: Console,
        options: ConsoleOptions,
    ) -> Measurement:
        return Measurement(options.max_width, options.max_width)

    def _render_empty(self, width: int, height: int) -> Text:
        if height == 1:
            return Text(" " * width)
        return Text("\n".join([" " * width] * height))

    def _sample_data(self, width: int) -> Sequence[float | None]:
        """Extract most recent data points to fit available width.

        If data is shorter than width, pads the left side with None values.
        If data is longer than width, takes only the most recent values.
        """
        data_len = len(self.data)
        if data_len >= width:
            return [self.data[i] for i in range(data_len - width, data_len)]

        padding = [None] * (width - data_len)
        return padding + [self.data[i] for i in range(data_len)]

    def _normalize_value(self, value: float) -> float:
        if self.max_value <= 0:
            return 0.0
        return min(value / self.max_value, 1.0)

    def _get_bar_character(self, normalized: float) -> str:
        bars_len = len(self.BARS) - 1
        idx = int(normalized * bars_len)

        return self.BARS[idx]

    def _get_multiline_character(
        self,
        normalized: float,
        threshold_low: float,
        threshold_high: float,
    ) -> str:
        if normalized >= threshold_high:
            return self.FULL_BLOCK

        if normalized >= threshold_low:
            fraction = (normalized - threshold_low) / (threshold_high - threshold_low)
            return self._get_bar_character(fraction)

        return " "

    def _render_single_line(self, sampled: Sequence[float | None]) -> str:
        chars: list[str] = []

        for val in sampled:
            if val is None:
                chars.append(" ")
            else:
                normalized = self._normalize_value(val)
                chars.append(self._get_bar_character(normalized))

        return "".join(chars)

    def _render_multi_line(self, sampled: Sequence[float | None], height: int) -> str:
        lines: list[str] = []

        for row in range(height):
            # Calculate threshold band for this row (top row = highest values)
            threshold_low = (height - row - 1) / height
            threshold_high = (height - row) / height

            line_chars: list[str] = []
            for val in sampled:
                if val is None:
                    line_chars.append(" ")
                else:
                    normalized = self._normalize_value(val)
                    char = self._get_multiline_character(
                        normalized,
                        threshold_low,
                        threshold_high,
                    )
                    line_chars.append(char)

            lines.append("".join(line_chars))

        return "\n".join(lines)
