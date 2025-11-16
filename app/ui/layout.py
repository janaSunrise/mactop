"""
╭─────────────── 'e-cpu' (50 x 7) ───────────────╮╭─────────────── 'p-cpu' (50 x 7) ───────────────╮
│                                                ││                                                │
│                                                ││                                                │
│              Layout(name='e-cpu')              ││              Layout(name='p-cpu')              │
│                                                ││                                                │
│                                                ││                                                │
╰────────────────────────────────────────────────╯╰────────────────────────────────────────────────╯
╭──────────────────────────────────────── 'gpu' (100 x 8) ─────────────────────────────────────────╮
│                                                                                                  │
│                                                                                                  │
│                                        Layout(name='gpu')                                        │
│                                                                                                  │
│                                                                                                  │
│                                                                                                  │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
╭─────── 'cpu' (33 x 10) ───────╮╭─────── 'gpu' (33 x 10) ───────╮╭─────── 'ane' (34 x 10) ────────╮
│                               ││                               ││                                │
│                               ││                               ││                                │
│                               ││                               ││                                │
│      Layout(name='cpu')       ││      Layout(name='gpu')       ││       Layout(name='ane')       │
│                               ││                               ││                                │
│                               ││                               ││                                │
│                               ││                               ││                                │
│                               ││                               ││                                │
╰───────────────────────────────╯╰───────────────────────────────╯╰────────────────────────────────╯

Dimensions shown on a 100x25 (WxH) terminal.

Stats panel: 60% height
Power panel: 40% height

Stats panel:
CPU panels: ratio = 1
GPU panels: ratio = 1 (equal splits)
"""

from collections import deque

from rich import box
from rich.console import Console
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ..config import MIN_WIDTH, MIN_HEIGHT, DEFAULT_STYLE, BORDER_STYLE, ERROR_STYLE
from ..lib.parser import SystemInfo, SystemMetrics
from .history import MetricsHistory
from .components import Sparkline


# Section: Stats panel
def create_cpu_panel(
    cluster_name: str, metrics: SystemMetrics, history: MetricsHistory
) -> Panel:
    if cluster_name == "E":
        clusters = [c for c in metrics.cpu.clusters if c.name == "E"]
        data = history.cpu_e_usage
    else:
        clusters = [c for c in metrics.cpu.clusters if c.name.startswith("P")]
        data = history.cpu_p_usage

    if not clusters:
        return Panel("", title=f"{cluster_name}-CPU", border_style=BORDER_STYLE)

    avg_usage = sum(c.usage_percent for c in clusters) / len(clusters)
    avg_freq = sum(c.freq_mhz for c in clusters) / len(clusters)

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


def create_gpu_panel(metrics: SystemMetrics, history: MetricsHistory) -> Panel:
    gpu = metrics.gpu

    sparkline = Sparkline(history.gpu_usage, max_value=100.0, style=DEFAULT_STYLE)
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


def create_stats_panel(
    system_info: SystemInfo, metrics: SystemMetrics, history: MetricsHistory
) -> Panel:
    # Top section
    cpu_layout = Layout()
    cpu_layout.split_row(
        Layout(create_cpu_panel("E", metrics, history), ratio=1),
        Layout(create_cpu_panel("P", metrics, history), ratio=1),
    )

    # Bottom section
    gpu_panel = create_gpu_panel(metrics, history)

    content_layout = Layout()
    content_layout.split_column(
        Layout(cpu_layout, ratio=1),
        Layout(gpu_panel, ratio=1),
    )

    specs = Text(
        f"{system_info.chip} ({system_info.e_cores}E+{system_info.p_cores}P+{system_info.gpu_cores}GPU)",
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


# Section: Power Panel
def create_power_subpanel(name: str, current: float, history: deque) -> Panel:
    max_val = max(history) if history else 1.0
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


def create_power_panel(metrics: SystemMetrics, history: MetricsHistory) -> Panel:
    current = metrics.power.combined_power_mw / 1000.0
    avg = (
        sum(history.total_power) / len(history.total_power)
        if history.total_power
        else 0.0
    )
    max_val = max(history.total_power) if history.total_power else 0.0

    cpu_panel = create_power_subpanel(
        "CPU", metrics.power.cpu_power_mw / 1000.0, history.cpu_power
    )
    gpu_panel = create_power_subpanel(
        "GPU", metrics.power.gpu_power_mw / 1000.0, history.gpu_power
    )
    ane_panel = create_power_subpanel(
        "ANE", metrics.power.ane_power_mw / 1000.0, history.ane_power
    )

    content_layout = Layout()
    content_layout.split_row(
        Layout(cpu_panel, ratio=1),
        Layout(gpu_panel, ratio=1),
        Layout(ane_panel, ratio=1),
    )

    title = Text(
        f"Power • {current:.2f}W (avg: {avg:.2f}W, max: {max_val:.2f}W)",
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


# Section: Main layout
def create_layout(
    system_info: SystemInfo,
    metrics: SystemMetrics,
    history: MetricsHistory,
    console: Console,
) -> Layout:
    width = console.width
    height = console.height

    # Check minimum size
    if width < MIN_WIDTH or height < MIN_HEIGHT:
        error_text = Text(
            f"Terminal too small.\nMinimum size: {MIN_WIDTH}x{MIN_HEIGHT}\nCurrent: {width}x{height}",
            style=f"bold {ERROR_STYLE}",
            justify="center",
        )
        return Layout(
            Panel(
                error_text,
                title="Error",
                title_align="center",
                border_style=ERROR_STYLE,
                box=box.ROUNDED,
            )
        )

    stats_panel = create_stats_panel(system_info, metrics, history)
    power_panel = create_power_panel(metrics, history)

    layout = Layout()
    layout.split_column(
        Layout(stats_panel, ratio=60),
        Layout(power_panel, ratio=40),
    )

    return layout
