"""
Layout structure:
┌─────────────────────────────────────────────────────┐
│                   Stats Panel (60%)                 │
│  ┌─────────────────────┐ ┌─────────────────────┐    │
│  │      E-CPU          │ │      P-CPU          │    │
│  │      (50%)          │ │      (50%)          │    │
│  └─────────────────────┘ └─────────────────────┘    │
│  ┌─────────────────────────────────────────────┐    │
│  │                 GPU (100%)                  │    │
│  └─────────────────────────────────────────────┘    │
├─────────────────────────────────────────────────────┤
│                   Power Panel (40%)                 │
│  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐    │
│  │     CPU     │ │     GPU     │ │     ANE     │    │
│  │    (1/3)    │ │    (1/3)    │ │    (1/3)    │    │
│  └─────────────┘ └─────────────┘ └─────────────┘    │
└─────────────────────────────────────────────────────┘
"""

from collections import deque

from rich import box
from rich.layout import Layout
from rich.panel import Panel
from rich.text import Text

from app.config import BORDER_STYLE, DEFAULT_STYLE
from app.lib.history import MetricsHistory
from app.lib.parser import SystemInfo, SystemMetrics

from .components import Sparkline


class LayoutBuilder:
    def __init__(self, system_info: SystemInfo) -> None:
        self.system_info = system_info

    def create_layout(self, metrics: SystemMetrics, history: MetricsHistory) -> Layout:
        stats_panel = self._create_stats_panel(metrics, history)
        power_panel = self._create_power_panel(metrics, history)

        layout = Layout()
        layout.split_column(
            Layout(stats_panel, ratio=60),
            Layout(power_panel, ratio=40),
        )

        return layout

    def _create_stats_panel(self, metrics: SystemMetrics, history: MetricsHistory) -> Panel:
        # Split CPU layout into E and P cores
        cpu_layout = Layout()
        cpu_layout.split_row(
            Layout(self._create_cpu_panel("E", metrics, history), ratio=1),
            Layout(self._create_cpu_panel("P", metrics, history), ratio=1),
        )

        gpu_panel = self._create_gpu_panel(metrics, history)

        # Stats section
        content_layout = Layout()
        content_layout.split_column(
            Layout(cpu_layout, ratio=1),
            Layout(gpu_panel, ratio=1),
        )

        specs = Text(
            f"{self.system_info.chip} ({self.system_info.e_cores}E+"
            f"{self.system_info.p_cores}P+{self.system_info.gpu_cores}GPU)",
            style=f"bold {DEFAULT_STYLE}",
        )

        return Panel(
            content_layout,
            title=specs,
            title_align="left",
            border_style=BORDER_STYLE,
            box=box.ROUNDED,
            padding=(0, 0),
        )

    def _create_cpu_panel(
        self,
        cluster_name: str,
        metrics: SystemMetrics,
        history: MetricsHistory,
    ) -> Panel:
        if cluster_name == "E":
            clusters = [c for c in metrics.cpu.clusters if c.name == "E"]
            data = history.cpu_e_usage
        else:
            clusters = [c for c in metrics.cpu.clusters if c.name.startswith("P")]
            data = history.cpu_p_usage

        if not clusters:
            return Panel("", title=f"{cluster_name}-CPU", border_style=BORDER_STYLE)

        cluster_count = len(clusters)
        avg_usage = sum(c.usage_percent for c in clusters) / cluster_count
        avg_freq = sum(c.freq_mhz for c in clusters) / cluster_count

        sparkline = Sparkline(data, max_value=100.0, style=DEFAULT_STYLE)
        title = Text(
            f"{cluster_name}-CPU • {avg_usage:.0f}% @ {avg_freq:.0f} MHz",
            style=f"bold {DEFAULT_STYLE}",
        )

        return Panel(
            sparkline,
            title=title,
            title_align="left",
            border_style=BORDER_STYLE,
            box=box.ROUNDED,
            padding=(0, 1),
        )

    def _create_gpu_panel(self, metrics: SystemMetrics, history: MetricsHistory) -> Panel:
        gpu = metrics.gpu

        sparkline = Sparkline(
            history.gpu_usage,
            max_value=100.0,
            style=DEFAULT_STYLE,
        )
        title = Text(
            f"GPU • {gpu.usage_percent:.0f}% @ {gpu.freq_mhz:.0f} MHz",
            style=f"bold {DEFAULT_STYLE}",
        )

        return Panel(
            sparkline,
            title=title,
            title_align="left",
            border_style=BORDER_STYLE,
            box=box.ROUNDED,
            padding=(0, 1),
        )

    def _create_power_panel(self, metrics: SystemMetrics, history: MetricsHistory) -> Panel:
        current = metrics.power.combined_power_w

        cpu_panel = self._create_power_subpanel(
            "CPU",
            metrics.power.cpu_power_w,
            history.cpu_power,
        )
        gpu_panel = self._create_power_subpanel(
            "GPU",
            metrics.power.gpu_power_w,
            history.gpu_power,
        )
        ane_panel = self._create_power_subpanel(
            "ANE",
            metrics.power.ane_power_w,
            history.ane_power,
        )

        content_layout = Layout()
        content_layout.split_row(
            Layout(cpu_panel, ratio=1),
            Layout(gpu_panel, ratio=1),
            Layout(ane_panel, ratio=1),
        )

        title = Text(
            f"Power • {current:.2f}W (avg: {history.total_power_avg:.2f}W, "
            f"max: {history.total_power_max:.2f}W)",
            style=f"bold {DEFAULT_STYLE}",
        )

        return Panel(
            content_layout,
            title=title,
            title_align="left",
            border_style=BORDER_STYLE,
            box=box.ROUNDED,
            padding=(0, 0),
        )

    def _create_power_subpanel(self, name: str, current: float, history: deque[float]) -> Panel:
        max_val = max(history) if history else 1.0
        max_val = max(max_val, 0.5)
        sparkline = Sparkline(history, max_value=max_val, style=DEFAULT_STYLE)
        title = Text(f"{name} • {current:.2f}W", style=f"bold {DEFAULT_STYLE}")

        return Panel(
            sparkline,
            title=title,
            title_align="left",
            border_style=BORDER_STYLE,
            box=box.ROUNDED,
            padding=(0, 1),
        )
