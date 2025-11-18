from rich.console import Console
from rich.live import Live

from .config import METRICS_COLLECTION_DURATION, REFRESH_RATE
from .lib.data import PowermetricsCollector, SystemInfoCollector
from .lib.history import MetricsHistory
from .logger import get_logger
from .ui.layout import create_layout

log = get_logger()


async def main() -> None:
    """Main function to run the app."""
    console = Console()

    log.info("[yellow]Collecting system information...[/yellow]")
    system_info_collector = SystemInfoCollector()
    system_info = await system_info_collector.collect()

    metrics_collector = PowermetricsCollector()
    history = MetricsHistory()

    log.info("[yellow]Starting monitoring...[/yellow]")

    metrics = await metrics_collector.collect(duration=METRICS_COLLECTION_DURATION)
    history.add(metrics)

    with Live(
        console=console,
        refresh_per_second=REFRESH_RATE,
        screen=True,
    ) as live:
        try:
            while True:
                layout = create_layout(system_info, metrics, history)
                live.update(layout)

                metrics = await metrics_collector.collect(
                    duration=METRICS_COLLECTION_DURATION,
                )
                history.add(metrics)

        except KeyboardInterrupt:
            pass
