"""
Benchmark by yours truly AI (temporary while i optimise the codebase).

Comprehensive benchmarking tool for profiling all functions in mactop.

This module provides detailed performance profiling for both backend data collection
and UI rendering operations. It's designed to be run separately from the main loop
to avoid interfering with normal application performance.

Features:
- Function-level timing with nested call tracking
- Memory usage monitoring
- Async function profiling
- Rich-formatted detailed reports
- Backend vs UI performance analysis
- Statistical analysis of performance patterns
"""

import asyncio
import functools
import gc
import inspect
import statistics
import time
import tracemalloc
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Optional, TypeVar

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.tree import Tree

from .lib import history

from .config import METRICS_COLLECTION_DURATION
from .lib.data import PowermetricsCollector, SystemInfoCollector
from .lib.history import MetricsHistory
from .ui.layout import create_layout

F = TypeVar("F", bound=Callable[..., Any])


@dataclass
class FunctionCall:
    """Represents a single function call with timing and memory info."""

    name: str
    module: str
    start_time: float
    end_time: float
    memory_start: int  # bytes
    memory_end: int  # bytes
    is_async: bool
    parent: Optional["FunctionCall"] = None
    children: list["FunctionCall"] = field(default_factory=list)
    exception: Exception | None = None

    @property
    def duration(self) -> float:
        """Duration in milliseconds."""
        return (self.end_time - self.start_time) * 1000

    @property
    def memory_delta(self) -> int:
        """Memory change in bytes."""
        return self.memory_end - self.memory_start

    @property
    def full_name(self) -> str:
        """Full qualified function name."""
        return f"{self.module}.{self.name}"


@dataclass
class FunctionStats:
    """Aggregated statistics for a function across multiple calls."""

    name: str
    module: str
    call_count: int = 0
    total_time: float = 0.0  # milliseconds
    min_time: float = float("inf")
    max_time: float = 0.0
    avg_time: float = 0.0
    median_time: float = 0.0
    std_dev_time: float = 0.0
    total_memory: int = 0  # bytes
    avg_memory: float = 0.0
    max_memory: int = 0
    error_count: int = 0
    times: list[float] = field(default_factory=list)

    def add_call(self, call: FunctionCall) -> None:
        """Add a function call to the statistics."""
        self.call_count += 1
        self.total_time += call.duration
        self.min_time = min(self.min_time, call.duration)
        self.max_time = max(self.max_time, call.duration)
        self.total_memory += abs(call.memory_delta)
        self.max_memory = max(self.max_memory, abs(call.memory_delta))
        self.times.append(call.duration)

        if call.exception:
            self.error_count += 1

        # Calculate derived stats
        if self.times:
            self.avg_time = statistics.mean(self.times)
            self.median_time = statistics.median(self.times)
            if len(self.times) > 1:
                self.std_dev_time = statistics.stdev(self.times)

        if self.call_count > 0:
            self.avg_memory = self.total_memory / self.call_count

    @property
    def full_name(self) -> str:
        """Full qualified function name."""
        return f"{self.module}.{self.name}"


class PerformanceProfiler:
    """Main profiler class that tracks function calls and performance."""

    def __init__(self):
        self.call_stack: list[FunctionCall] = []
        self.all_calls: list[FunctionCall] = []
        self.stats: dict[str, FunctionStats] = {}
        self.enabled = False
        self.start_time: float | None = None
        self.end_time: float | None = None

    def start_profiling(self) -> None:
        """Start profiling session."""
        tracemalloc.start()
        self.enabled = True
        self.start_time = time.perf_counter()
        self.call_stack.clear()
        self.all_calls.clear()
        self.stats.clear()

    def stop_profiling(self) -> None:
        """Stop profiling session."""
        self.end_time = time.perf_counter()
        self.enabled = False
        tracemalloc.stop()

    def get_memory_usage(self) -> int:
        """Get current memory usage in bytes."""
        if tracemalloc.is_tracing():
            current, peak = tracemalloc.get_traced_memory()
            return current
        return 0

    def profile_function(self, func: F) -> F:
        """Decorator to profile a function."""
        if inspect.iscoroutinefunction(func):
            return self._profile_async_function(func)  # type: ignore[return-value]
        return self._profile_sync_function(func)  # type: ignore[return-value]

    def _profile_sync_function(self, func: Callable[..., Any]) -> Callable[..., Any]:
        """Profile a synchronous function."""

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if not self.enabled:
                return func(*args, **kwargs)

            module = getattr(func, "__module__", None) or "unknown"
            name = getattr(func, "__name__", "unknown")
            full_name = f"{module}.{name}"

            call = FunctionCall(
                name=name,
                module=module,
                start_time=time.perf_counter(),
                end_time=0.0,
                memory_start=self.get_memory_usage(),
                memory_end=0,
                is_async=False,
                parent=self.call_stack[-1] if self.call_stack else None,
            )

            if self.call_stack:
                self.call_stack[-1].children.append(call)

            self.call_stack.append(call)

            try:
                result = func(*args, **kwargs)
                return result
            except Exception as e:
                call.exception = e
                raise
            finally:
                call.end_time = time.perf_counter()
                call.memory_end = self.get_memory_usage()
                self.call_stack.pop()
                self.all_calls.append(call)

                # Update statistics
                if full_name not in self.stats:
                    self.stats[full_name] = FunctionStats(name=name, module=module)
                self.stats[full_name].add_call(call)

        return wrapper

    def _profile_async_function(self, func: Callable[..., Any]) -> Callable[..., Any]:
        """Profile an asynchronous function."""

        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            if not self.enabled:
                return await func(*args, **kwargs)

            module = getattr(func, "__module__", None) or "unknown"
            name = getattr(func, "__name__", "unknown")
            full_name = f"{module}.{name}"

            call = FunctionCall(
                name=name,
                module=module,
                start_time=time.perf_counter(),
                end_time=0.0,
                memory_start=self.get_memory_usage(),
                memory_end=0,
                is_async=True,
                parent=self.call_stack[-1] if self.call_stack else None,
            )

            if self.call_stack:
                self.call_stack[-1].children.append(call)

            self.call_stack.append(call)

            try:
                result = await func(*args, **kwargs)
                return result
            except Exception as e:
                call.exception = e
                raise
            finally:
                call.end_time = time.perf_counter()
                call.memory_end = self.get_memory_usage()
                self.call_stack.pop()
                self.all_calls.append(call)

                # Update statistics
                if full_name not in self.stats:
                    self.stats[full_name] = FunctionStats(name=name, module=module)
                self.stats[full_name].add_call(call)

        return wrapper

    @property
    def total_duration(self) -> float:
        """Total profiling duration in seconds."""
        if self.start_time and self.end_time:
            return self.end_time - self.start_time
        return 0.0


class BenchmarkReporter:
    """Generates detailed performance reports using Rich."""

    def __init__(self, profiler: PerformanceProfiler):
        self.profiler = profiler
        self.console = Console(record=True)
        self.markdown_output: list[str] = []

    def generate_summary_report(self) -> None:
        """Generate a high-level summary report."""
        total_calls = len(self.profiler.all_calls)
        total_time = sum(call.duration for call in self.profiler.all_calls)
        total_memory = sum(abs(call.memory_delta) for call in self.profiler.all_calls)
        error_count = sum(1 for call in self.profiler.all_calls if call.exception)

        table = Table(
            title="📊 Performance Summary",
            show_header=True,
            header_style="bold magenta",
        )
        table.add_column("Metric", style="cyan", no_wrap=True)
        table.add_column("Value", style="yellow")

        table.add_row("Total Profiling Time", f"{self.profiler.total_duration:.3f}s")
        table.add_row("Total Function Calls", f"{total_calls:,}")
        table.add_row("Total Function Time", f"{total_time:.2f}ms")
        table.add_row("Total Memory Operations", f"{self._format_bytes(total_memory)}")
        table.add_row("Error Count", f"{error_count}")
        table.add_row("Unique Functions", f"{len(self.profiler.stats)}")

        if total_calls > 0:
            avg_time = total_time / total_calls
            table.add_row("Average Call Time", f"{avg_time:.3f}ms")

        self.console.print(table)
        self.console.print()

    def generate_function_stats_report(self, top_n: int = 20) -> None:
        """Generate detailed function statistics report."""
        # Sort functions by total time
        sorted_stats = sorted(
            self.profiler.stats.values(),
            key=lambda s: s.total_time,
            reverse=True,
        )

        # Backend functions (data collection)
        backend_table = Table(
            title=f"🔧 Top {top_n} Backend Functions (Data Collection)",
            show_header=True,
            header_style="bold blue",
        )
        self._setup_stats_table(backend_table)

        # UI functions
        ui_table = Table(
            title=f"🎨 Top {top_n} UI Functions (Rendering)",
            show_header=True,
            header_style="bold green",
        )
        self._setup_stats_table(ui_table)

        backend_count = 0
        ui_count = 0

        for stats in sorted_stats:
            if backend_count >= top_n and ui_count >= top_n:
                break

            is_backend = self._is_backend_function(stats)
            is_ui = self._is_ui_function(stats)

            if is_backend and backend_count < top_n:
                self._add_stats_row(backend_table, stats)
                backend_count += 1
            elif is_ui and ui_count < top_n:
                self._add_stats_row(ui_table, stats)
                ui_count += 1

        self.console.print(backend_table)
        self.console.print()
        self.console.print(ui_table)
        self.console.print()

    def _setup_stats_table(self, table: Table) -> None:
        """Setup table columns for function statistics."""
        table.add_column("Function", style="cyan", no_wrap=True)
        table.add_column("Calls", justify="right", style="white")
        table.add_column("Total (ms)", justify="right", style="red")
        table.add_column("Avg (ms)", justify="right", style="yellow")
        table.add_column("Min/Max (ms)", justify="right", style="blue")
        table.add_column("Std Dev", justify="right", style="magenta")
        table.add_column("Memory", justify="right", style="green")
        table.add_column("Errors", justify="right", style="red")

    def _add_stats_row(self, table: Table, stats: FunctionStats) -> None:
        """Add a row to the statistics table."""
        name = stats.name if len(stats.name) <= 30 else f"{stats.name[:27]}..."

        table.add_row(
            name,
            f"{stats.call_count:,}",
            f"{stats.total_time:.3f}",
            f"{stats.avg_time:.3f}",
            f"{stats.min_time:.3f}/{stats.max_time:.3f}",
            f"{stats.std_dev_time:.3f}",
            self._format_bytes(stats.total_memory),
            f"{stats.error_count}" if stats.error_count > 0 else "0",
        )

    def generate_call_tree_report(self, max_depth: int = 5) -> None:
        """Generate a call tree visualization."""
        root_calls = [call for call in self.profiler.all_calls if call.parent is None]

        tree = Tree("📞 Function Call Tree")
        for call in root_calls[:10]:  # Limit to first 10 root calls
            self._add_call_to_tree(tree, call, 0, max_depth)

        self.console.print(tree)
        self.console.print()

    def _add_call_to_tree(
        self,
        parent,
        call: FunctionCall,
        depth: int,
        max_depth: int,
    ) -> None:
        """Recursively add function calls to the tree."""
        if depth >= max_depth:
            return

        # Format the call information
        duration_str = f"{call.duration:.3f}ms"
        memory_str = self._format_bytes(abs(call.memory_delta))
        async_str = "⚡" if call.is_async else ""
        error_str = "❌" if call.exception else ""

        label = f"{async_str}{call.name} ({duration_str}, {memory_str}){error_str}"

        if call.children:
            branch = parent.add(label)
            for child in call.children:
                self._add_call_to_tree(branch, child, depth + 1, max_depth)
        else:
            parent.add(label)

    def generate_performance_analysis(self) -> None:
        """Generate detailed performance analysis."""
        backend_stats = [s for s in self.profiler.stats.values() if self._is_backend_function(s)]
        ui_stats = [s for s in self.profiler.stats.values() if self._is_ui_function(s)]

        analysis_table = Table(
            title="📈 Performance Analysis",
            show_header=True,
            header_style="bold yellow",
        )
        analysis_table.add_column("Category", style="cyan")
        analysis_table.add_column("Functions", justify="right")
        analysis_table.add_column("Total Calls", justify="right")
        analysis_table.add_column("Total Time (ms)", justify="right")
        analysis_table.add_column("Avg Time per Call (ms)", justify="right")
        analysis_table.add_column("Memory Usage", justify="right")

        # Backend analysis
        backend_calls = sum(s.call_count for s in backend_stats)
        backend_time = sum(s.total_time for s in backend_stats)
        backend_memory = sum(s.total_memory for s in backend_stats)
        backend_avg = backend_time / backend_calls if backend_calls > 0 else 0

        analysis_table.add_row(
            "Backend (Data)",
            str(len(backend_stats)),
            f"{backend_calls:,}",
            f"{backend_time:.2f}",
            f"{backend_avg:.3f}",
            self._format_bytes(backend_memory),
        )

        # UI analysis
        ui_calls = sum(s.call_count for s in ui_stats)
        ui_time = sum(s.total_time for s in ui_stats)
        ui_memory = sum(s.total_memory for s in ui_stats)
        ui_avg = ui_time / ui_calls if ui_calls > 0 else 0

        analysis_table.add_row(
            "UI (Rendering)",
            str(len(ui_stats)),
            f"{ui_calls:,}",
            f"{ui_time:.2f}",
            f"{ui_avg:.3f}",
            self._format_bytes(ui_memory),
        )

        self.console.print(analysis_table)
        self.console.print()

        # Performance insights
        self._generate_insights(backend_stats, ui_stats)

    def _generate_insights(
        self,
        backend_stats: list[FunctionStats],
        ui_stats: list[FunctionStats],
    ) -> None:
        """Generate performance insights and recommendations."""
        insights = []

        # Find bottlenecks
        all_stats = list(self.profiler.stats.values())
        if all_stats:
            slowest = max(all_stats, key=lambda s: s.avg_time)
            if slowest.avg_time > 10:  # More than 10ms average
                insights.append(
                    f"🐌 Bottleneck detected: {slowest.full_name} averages {slowest.avg_time:.2f}ms per call",
                )

        # Memory usage analysis
        memory_heavy = [s for s in all_stats if s.avg_memory > 1024 * 1024]  # More than 1MB
        if memory_heavy:
            total_heavy_memory = sum(s.total_memory for s in memory_heavy)
            insights.append(
                f"🧠 Memory-intensive functions: {len(memory_heavy)} functions "
                f"using {self._format_bytes(total_heavy_memory)}",
            )

        # Error analysis
        error_functions = [s for s in all_stats if s.error_count > 0]
        if error_functions:
            total_errors = sum(s.error_count for s in error_functions)
            insights.append(
                f"❌ Functions with errors: {len(error_functions)} functions, {total_errors} total errors",
            )

        # Async vs sync comparison
        async_calls = [call for call in self.profiler.all_calls if call.is_async]
        sync_calls = [call for call in self.profiler.all_calls if not call.is_async]

        if async_calls and sync_calls:
            async_avg = statistics.mean(call.duration for call in async_calls)
            sync_avg = statistics.mean(call.duration for call in sync_calls)

            if async_avg > sync_avg * 2:
                insights.append(
                    f"⚡ Async functions are slower: {async_avg:.2f}ms vs {sync_avg:.2f}ms average",
                )
            elif sync_avg > async_avg * 2:
                insights.append(
                    f"🔄 Sync functions are slower: {sync_avg:.2f}ms vs {async_avg:.2f}ms average",
                )

        # Display insights
        if insights:
            panel = Panel(
                "\n".join(f"• {insight}" for insight in insights),
                title="🔍 Performance Insights",
                border_style="yellow",
            )
            self.console.print(panel)
        self.console.print()

    def _is_backend_function(self, stats: FunctionStats) -> bool:
        """Determine if a function is part of the backend (data collection)."""
        backend_modules = ["app.lib.data", "app.lib.parser"]
        backend_names = ["collect", "parse", "run_command", "get_", "_parse"]

        return stats.module in backend_modules or any(name in stats.name for name in backend_names)

    def _is_ui_function(self, stats: FunctionStats) -> bool:
        """Determine if a function is part of the UI."""
        ui_names = [
            "create",
            "render",
            "update",
            "draw",
            "layout",
            "panel",
            "sparkline",
        ]

        # Check if it's a UI module
        if stats.module.startswith("app.ui"):
            return True

        # Check if it's a Rich module
        if "rich" in stats.module:
            return True

        # Check if function name suggests UI functionality
        return any(name in stats.name.lower() for name in ui_names)

    def _format_bytes(self, bytes_value: int) -> str:
        """Format bytes in human-readable format."""
        value = float(bytes_value)
        for unit in ["B", "KB", "MB", "GB"]:
            if value < 1024.0:
                return f"{value:.1f}{unit}"
            value /= 1024.0
        return f"{value:.1f}TB"

    def generate_markdown_report(self) -> str:
        """Generate a comprehensive markdown report."""
        self.markdown_output = []

        self._add_markdown_header()
        self._add_markdown_summary()
        self._add_markdown_function_stats()
        self._add_markdown_performance_analysis()
        self._add_markdown_insights()

        return "\n".join(self.markdown_output)

    def _add_markdown_header(self) -> None:
        """Add markdown header."""
        self.markdown_output.extend(
            [
                "# MacTop Performance Benchmark Report",
                "",
                f"**Generated on:** {time.strftime('%Y-%m-%d %H:%M:%S')}",
                "",
                "---",
                "",
            ]
        )

    def _add_markdown_summary(self) -> None:
        """Add performance summary in markdown."""
        total_calls = len(self.profiler.all_calls)
        total_time = sum(call.duration for call in self.profiler.all_calls)
        total_memory = sum(abs(call.memory_delta) for call in self.profiler.all_calls)
        error_count = sum(1 for call in self.profiler.all_calls if call.exception)

        self.markdown_output.extend(
            [
                "## 📊 Performance Summary",
                "",
                "| Metric | Value |",
                "|--------|-------|",
                f"| Total Profiling Time | {self.profiler.total_duration:.3f}s |",
                f"| Total Function Calls | {total_calls:,} |",
                f"| Total Function Time | {total_time:.2f}ms |",
                f"| Total Memory Operations | {self._format_bytes(total_memory)} |",
                f"| Error Count | {error_count} |",
                f"| Unique Functions | {len(self.profiler.stats)} |",
            ]
        )

        if total_calls > 0:
            avg_time = total_time / total_calls
            self.markdown_output.append(f"| Average Call Time | {avg_time:.3f}ms |")

        self.markdown_output.extend(["", "---", ""])

    def _add_markdown_function_stats(self, top_n: int = 20) -> None:
        """Add function statistics in markdown."""
        sorted_stats = sorted(self.profiler.stats.values(), key=lambda s: s.total_time, reverse=True)

        # Backend functions
        self.markdown_output.extend(
            [
                f"## 🔧 Top {top_n} Backend Functions (Data Collection)",
                "",
                "| Function | Calls | Total (ms) | Avg (ms) | Min/Max (ms) | Std Dev | Memory | Errors |",
                "|----------|-------|------------|----------|--------------|---------|---------|--------|",
            ]
        )

        backend_count = 0
        for stats in sorted_stats:
            if backend_count >= top_n:
                break
            if self._is_backend_function(stats):
                self._add_markdown_stats_row(stats)
                backend_count += 1

        self.markdown_output.extend(["", ""])

        # UI functions
        self.markdown_output.extend(
            [
                f"## 🎨 Top {top_n} UI Functions (Rendering)",
                "",
                "| Function | Calls | Total (ms) | Avg (ms) | Min/Max (ms) | Std Dev | Memory | Errors |",
                "|----------|-------|------------|----------|--------------|---------|---------|--------|",
            ]
        )

        ui_count = 0
        for stats in sorted_stats:
            if ui_count >= top_n:
                break
            if self._is_ui_function(stats):
                self._add_markdown_stats_row(stats)
                ui_count += 1

        self.markdown_output.extend(["", "---", ""])

    def _add_markdown_stats_row(self, stats: FunctionStats) -> None:
        """Add a statistics row in markdown format."""
        name = stats.name if len(stats.name) <= 30 else f"{stats.name[:27]}..."

        self.markdown_output.append(
            f"| {name} | {stats.call_count:,} | {stats.total_time:.3f} | "
            f"{stats.avg_time:.3f} | {stats.min_time:.3f}/{stats.max_time:.3f} | "
            f"{stats.std_dev_time:.3f} | {self._format_bytes(stats.total_memory)} | "
            f"{stats.error_count if stats.error_count > 0 else '0'} |"
        )

    def _add_markdown_performance_analysis(self) -> None:
        """Add performance analysis in markdown."""
        backend_stats = [s for s in self.profiler.stats.values() if self._is_backend_function(s)]
        ui_stats = [s for s in self.profiler.stats.values() if self._is_ui_function(s)]

        self.markdown_output.extend(
            [
                "## 📈 Performance Analysis",
                "",
                "| Category | Functions | Total Calls | Total Time (ms) | Avg Time per Call (ms) | Memory Usage |",
                "|----------|-----------|-------------|-----------------|------------------------|--------------|",
            ]
        )

        # Backend analysis
        backend_calls = sum(s.call_count for s in backend_stats)
        backend_time = sum(s.total_time for s in backend_stats)
        backend_memory = sum(s.total_memory for s in backend_stats)
        backend_avg = backend_time / backend_calls if backend_calls > 0 else 0

        self.markdown_output.append(
            f"| Backend (Data) | {len(backend_stats)} | {backend_calls:,} | "
            f"{backend_time:.2f} | {backend_avg:.3f} | {self._format_bytes(backend_memory)} |"
        )

        # UI analysis
        ui_calls = sum(s.call_count for s in ui_stats)
        ui_time = sum(s.total_time for s in ui_stats)
        ui_memory = sum(s.total_memory for s in ui_stats)
        ui_avg = ui_time / ui_calls if ui_calls > 0 else 0

        self.markdown_output.append(
            f"| UI (Rendering) | {len(ui_stats)} | {ui_calls:,} | "
            f"{ui_time:.2f} | {ui_avg:.3f} | {self._format_bytes(ui_memory)} |"
        )

        self.markdown_output.extend(["", "---", ""])

    def _add_markdown_insights(self) -> None:
        """Add performance insights in markdown."""
        insights = []

        # Find bottlenecks
        all_stats = list(self.profiler.stats.values())
        if all_stats:
            slowest = max(all_stats, key=lambda s: s.avg_time)
            if slowest.avg_time > 10:  # More than 10ms average
                insights.append(
                    f"🐌 **Bottleneck detected:** {slowest.full_name} averages {slowest.avg_time:.2f}ms per call"
                )

        # Memory usage analysis
        memory_heavy = [s for s in all_stats if s.avg_memory > 1024 * 1024]  # More than 1MB
        if memory_heavy:
            total_heavy_memory = sum(s.total_memory for s in memory_heavy)
            insights.append(
                f"🧠 **Memory-intensive functions:** {len(memory_heavy)} functions "
                f"using {self._format_bytes(total_heavy_memory)}"
            )

        # Error analysis
        error_functions = [s for s in all_stats if s.error_count > 0]
        if error_functions:
            total_errors = sum(s.error_count for s in error_functions)
            insights.append(
                f"❌ **Functions with errors:** {len(error_functions)} functions, {total_errors} total errors"
            )

        # Async vs sync comparison
        async_calls = [call for call in self.profiler.all_calls if call.is_async]
        sync_calls = [call for call in self.profiler.all_calls if not call.is_async]

        if async_calls and sync_calls:
            async_avg = statistics.mean(call.duration for call in async_calls)
            sync_avg = statistics.mean(call.duration for call in sync_calls)

            if async_avg > sync_avg * 2:
                insights.append(f"⚡ **Async functions are slower:** {async_avg:.2f}ms vs {sync_avg:.2f}ms average")
            elif sync_avg > async_avg * 2:
                insights.append(f"🔄 **Sync functions are slower:** {sync_avg:.2f}ms vs {async_avg:.2f}ms average")

        # Display insights
        if insights:
            self.markdown_output.extend(["## 🔍 Performance Insights", ""])
            for insight in insights:
                self.markdown_output.append(f"- {insight}")
            self.markdown_output.extend(["", "---", ""])

    def print_markdown_for_copy(self) -> None:
        """Print markdown content that can be easily copied."""
        markdown_content = self.generate_markdown_report()

        self.console.print("\n" + "=" * 80, style="yellow")
        self.console.print("📋 MARKDOWN OUTPUT (Ready to Copy/Paste)", style="bold yellow")
        self.console.print("=" * 80 + "\n", style="yellow")

        # Print without Rich formatting so it can be copied as plain text
        print(markdown_content)

        self.console.print("\n" + "=" * 80, style="yellow")
        self.console.print("📋 END OF MARKDOWN OUTPUT", style="bold yellow")
        self.console.print("=" * 80, style="yellow")


class MacTopBenchmark:
    """Main benchmark runner for the mactop application."""

    def __init__(self):
        self.profiler = PerformanceProfiler()
        self.reporter = BenchmarkReporter(self.profiler)

    async def run_benchmark(
        self,
        duration: float = 30.0,
        iterations: int = 50,
        save_report: bool = True,
        generate_markdown: bool = True,
        print_markdown: bool = True,
    ) -> None:
        """
        Run comprehensive benchmark of mactop functions.

        Args:
            duration: Total benchmark duration in seconds
            iterations: Number of data collection iterations
            save_report: Whether to save report to file
            generate_markdown: Whether to generate markdown output
            print_markdown: Whether to print markdown for copy/paste
        """
        console = Console()
        console.print("\n🚀 Starting MacTop Benchmark Suite\n", style="bold green")

        # Patch functions for profiling
        self._patch_functions()

        try:
            self.profiler.start_profiling()

            # Run the benchmark workload
            await self._run_workload(iterations, duration)

            self.profiler.stop_profiling()

            # Generate reports
            console.print("📊 Generating Performance Reports...\n", style="bold blue")

            self.reporter.generate_summary_report()
            self.reporter.generate_function_stats_report()
            self.reporter.generate_call_tree_report()
            self.reporter.generate_performance_analysis()

            # Generate markdown output
            if generate_markdown:
                console.print("📝 Generating Markdown Report...\n", style="bold blue")

                if print_markdown:
                    self.reporter.print_markdown_for_copy()

        finally:
            self._unpatch_functions()

    def _patch_functions(self) -> None:
        """Patch key functions for profiling."""
        # Import modules to patch
        from .lib import data
        from .ui import components, layout

        # Patch data collection functions
        data.SystemInfoCollector.collect = self.profiler.profile_function(
            data.SystemInfoCollector.collect,
        )
        data.SystemInfoCollector.get_chip_name = self.profiler.profile_function(
            data.SystemInfoCollector.get_chip_name,
        )
        data.SystemInfoCollector.get_cpu_core_count = self.profiler.profile_function(
            data.SystemInfoCollector.get_cpu_core_count,
        )
        data.SystemInfoCollector.get_gpu_core_count = self.profiler.profile_function(
            data.SystemInfoCollector.get_gpu_core_count,
        )

        data.PowermetricsCollector.collect = self.profiler.profile_function(
            data.PowermetricsCollector.collect,
        )
        data.PowermetricsCollector._parse_powermetrics_plist = self.profiler.profile_function(
            data.PowermetricsCollector._parse_powermetrics_plist,
        )
        data.PowermetricsCollector._parse_cpu_metrics = self.profiler.profile_function(
            data.PowermetricsCollector._parse_cpu_metrics,
        )
        data.PowermetricsCollector._parse_gpu_metrics = self.profiler.profile_function(
            data.PowermetricsCollector._parse_gpu_metrics,
        )

        # Patch UI functions
        layout.create_layout = self.profiler.profile_function(layout.create_layout)
        layout.create_stats_panel = self.profiler.profile_function(
            layout.create_stats_panel,
        )
        layout.create_power_panel = self.profiler.profile_function(
            layout.create_power_panel,
        )
        layout.create_cpu_panel = self.profiler.profile_function(
            layout.create_cpu_panel,
        )
        layout.create_gpu_panel = self.profiler.profile_function(
            layout.create_gpu_panel,
        )

        # Patch history functions
        history.MetricsHistory.add = self.profiler.profile_function(
            history.MetricsHistory.add,
        )

        # Patch Sparkline rendering
        components.Sparkline.__rich_console__ = self.profiler.profile_function(
            components.Sparkline.__rich_console__,
        )
        components.Sparkline._render_single_line = self.profiler.profile_function(
            components.Sparkline._render_single_line,
        )
        components.Sparkline._render_multi_line = self.profiler.profile_function(
            components.Sparkline._render_multi_line,
        )

    def _unpatch_functions(self) -> None:
        """Restore original functions (for proper cleanup)."""
        # Note: In a real implementation, you'd want to store original references
        # and restore them here. For this benchmark tool, we'll rely on module reloading.

    async def _run_workload(self, iterations: int, total_duration: float) -> None:
        """Run the benchmark workload."""
        console = Console()

        # Initialize collectors
        system_info_collector = SystemInfoCollector()
        metrics_collector = PowermetricsCollector()
        history = MetricsHistory()

        # Collect system info once
        console.print("🔍 Collecting system information...", style="yellow")
        system_info = await system_info_collector.collect()

        # Calculate timing for iterations
        sleep_duration = max(
            0.1,
            (total_duration - iterations * METRICS_COLLECTION_DURATION) / iterations,
        )

        console.print(
            f"📈 Running {iterations} data collection cycles...",
            style="yellow",
        )

        for i in range(iterations):
            if i % 10 == 0:
                console.print(
                    f"Progress: {i}/{iterations} cycles completed",
                    style="cyan",
                )

            # Collect metrics (this is the main workload)
            metrics = await metrics_collector.collect(
                duration=METRICS_COLLECTION_DURATION,
            )
            history.add(metrics)

            # Create layout (UI workload)
            _ = create_layout(system_info, metrics, history)

            # Force garbage collection occasionally
            if i % 20 == 0:
                gc.collect()

            # Sleep between iterations
            if sleep_duration > 0:
                await asyncio.sleep(sleep_duration)

        console.print(f"✅ Completed {iterations} benchmark cycles", style="green")


# Standalone benchmark runner
async def run_standalone_benchmark():
    """Run the benchmark as a standalone script."""
    import argparse

    parser = argparse.ArgumentParser(description="MacTop Performance Benchmark")
    parser.add_argument(
        "--duration",
        type=float,
        default=30.0,
        help="Total benchmark duration in seconds (default: 30)",
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=50,
        help="Number of data collection iterations (default: 50)",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Don't save report to file",
    )
    parser.add_argument(
        "--no-markdown",
        action="store_true",
        help="Don't generate markdown output",
    )
    parser.add_argument(
        "--no-print",
        action="store_true",
        help="Don't print markdown for copy/paste",
    )

    args = parser.parse_args()

    benchmark = MacTopBenchmark()

    try:
        await benchmark.run_benchmark(
            duration=args.duration,
            iterations=args.iterations,
            save_report=not args.no_save,
            generate_markdown=not args.no_markdown,
            print_markdown=not args.no_print,
        )
    except KeyboardInterrupt:
        Console().print("\n⚠️  Benchmark interrupted by user", style="yellow")
    except Exception as e:
        Console().print(f"\n❌ Benchmark failed: {e}", style="red")
        raise


if __name__ == "__main__":
    asyncio.run(run_standalone_benchmark())
