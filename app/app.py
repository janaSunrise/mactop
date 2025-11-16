from rich.console import Console
from rich.live import Live

from .config import REFRESH_RATE, METRICS_COLLECTION_DURATION
from .lib.data import SystemInfoCollector, PowermetricsCollector
from .ui.history import MetricsHistory
from .ui.layout import create_layout


async def main():
    console = Console()

    console.print("[yellow]Collecting system information...[/yellow]")
    system_info_collector = SystemInfoCollector()
    system_info = await system_info_collector.collect()

    metrics_collector = PowermetricsCollector()
    history = MetricsHistory()

    console.print("[yellow]Starting monitoring...[/yellow]")

    metrics = await metrics_collector.collect(duration=METRICS_COLLECTION_DURATION)
    history.add(metrics)

    with Live(console=console, refresh_per_second=REFRESH_RATE, screen=True) as live:
        try:
            while True:
                layout = create_layout(system_info, metrics, history, console)
                live.update(layout)

                metrics = await metrics_collector.collect(
                    duration=METRICS_COLLECTION_DURATION
                )
                history.add(metrics)

        except KeyboardInterrupt:
            pass
