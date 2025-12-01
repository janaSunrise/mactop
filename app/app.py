import asyncio
import contextlib

from rich.console import Console
from rich.live import Live

from .config import REFRESH_RATE, SAMPLING_INTERVAL
from .lib.data import PowermetricsCollector, SystemInfoCollector
from .lib.history import MetricsHistory
from .lib.parser import SystemInfo, SystemMetrics
from .logger import get_logger
from .ui.layout import LayoutBuilder

log = get_logger()


class MactopApp:
    def __init__(self) -> None:
        self.console = Console()
        self.history = MetricsHistory()
        self.metrics_collector = PowermetricsCollector()
        self.layout_builder: LayoutBuilder | None = None

        self.system_info: SystemInfo | None = None
        self.current_metrics: SystemMetrics | None = None

        self._collection_task: asyncio.Task[None] | None = None
        self._metrics_ready = asyncio.Event()

    async def initialise(self) -> None:
        log.info("[yellow]Collecting system information...[/yellow]")
        self.system_info = await SystemInfoCollector().collect()
        self.layout_builder = LayoutBuilder(self.system_info)

    async def _collect_metrics(self) -> None:
        async for metrics in self.metrics_collector.collect(interval=SAMPLING_INTERVAL):
            self.current_metrics = metrics
            self.history.add(metrics)
            self._metrics_ready.set()

    async def _wait_for_initial_metrics(self) -> None:
        log.info("[yellow]Waiting for initial metrics...[/yellow]")
        _ = await self._metrics_ready.wait()

    async def _render_loop(self, live: Live) -> None:
        while True:
            if self.current_metrics and self.layout_builder:
                layout = self.layout_builder.create_layout(
                    self.current_metrics,
                    self.history,
                )
                live.update(layout)

            await asyncio.sleep(1 / REFRESH_RATE)

    async def _cleanup(self) -> None:
        if self._collection_task:
            _ = self._collection_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._collection_task

    async def run(self) -> None:
        await self.initialise()

        # Start background metrics collection
        self._collection_task = asyncio.create_task(self._collect_metrics())

        # Wait for first sample
        await self._wait_for_initial_metrics()

        log.info("[yellow]Starting monitoring...[/yellow]")

        with Live(
            console=self.console,
            refresh_per_second=REFRESH_RATE,
            screen=True,
        ) as live:
            try:
                await self._render_loop(live)
            except KeyboardInterrupt:
                # Allow graceful shutdown on Ctrl+C
                log.info("Exiting...")
            finally:
                await self._cleanup()
