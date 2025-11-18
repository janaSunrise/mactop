"""Benchmarking and profiling tool for mactop backend and TUI performance analysis.

This module provides comprehensive profiling capabilities:
- Backend stats (data collection performance)
- TUI stats (rendering performance)
- Function-level timing and call counts
- Call tree visualization
- Memory usage tracking
"""

import asyncio
import cProfile
import io
import pstats
import sys
import time
from dataclasses import dataclass
from typing import Any

from .config import METRICS_COLLECTION_DURATION
from .lib.data import PowermetricsCollector, SystemInfoCollector
from .lib.history import MetricsHistory
from .ui.layout import create_layout


@dataclass
class BenchmarkResult:
    """Stores benchmark results for a specific operation."""

    name: str
    total_time: float
    call_count: int
    avg_time: float
    min_time: float
    max_time: float
    total_calls: int  # Total function calls made during execution
    primitive_calls: int  # Non-recursive calls
    profile_stats: pstats.Stats | None = None


@dataclass
class FunctionStats:
    """Statistics for individual function calls."""

    function_name: str
    filename: str
    line_number: int
    call_count: int
    total_time: float
    cumulative_time: float
    time_per_call: float
    cumulative_per_call: float


class Profiler:
    """Context manager for profiling code execution."""

    def __init__(self, name: str):
        self.name = name
        self.profiler = cProfile.Profile()
        self.start_time = 0.0
        self.end_time = 0.0

    def __enter__(self):
        self.start_time = time.perf_counter()
        self.profiler.enable()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.profiler.disable()
        self.end_time = time.perf_counter()

    def get_stats(self) -> pstats.Stats:
        """Get profiling statistics."""
        stream = io.StringIO()
        stats = pstats.Stats(self.profiler, stream=stream)
        return stats

    def get_elapsed_time(self) -> float:
        """Get total elapsed time in seconds."""
        return self.end_time - self.start_time


class BenchmarkRunner:
    """Orchestrates benchmarking of backend and TUI components."""

    def __init__(self, iterations: int = 10):
        self.iterations = iterations
        self.results: dict[str, BenchmarkResult] = {}

    async def benchmark_backend(self) -> None:
        """Benchmark backend data collection operations."""
        print("Benchmarking Backend Components...")

        # Benchmark system info collection
        await self._benchmark_async_operation(
            "System Info Collection",
            self._collect_system_info,
            iterations=3,  # Fewer iterations for system info
        )

        # Benchmark powermetrics collection
        await self._benchmark_async_operation(
            "Powermetrics Collection",
            self._collect_powermetrics,
            iterations=self.iterations,
        )

        # Benchmark full backend cycle
        await self._benchmark_async_operation(
            "Full Backend Cycle",
            self._full_backend_cycle,
            iterations=self.iterations,
        )

    async def benchmark_tui(self) -> None:
        """Benchmark TUI rendering operations."""
        print("Benchmarking TUI Components...")

        # Setup required for TUI benchmarking
        system_info_collector = SystemInfoCollector()
        system_info = await system_info_collector.collect()

        metrics_collector = PowermetricsCollector()
        metrics = await metrics_collector.collect(duration=METRICS_COLLECTION_DURATION)

        history = MetricsHistory()
        for _ in range(10):  # Populate history
            history.add(metrics)

        # Benchmark layout creation
        await self._benchmark_sync_operation(
            "Layout Creation",
            lambda: create_layout(system_info, metrics, history),
            iterations=self.iterations * 10,  # More iterations for fast operations
        )

        # Benchmark full render cycle
        await self._benchmark_async_operation(
            "Full Render Cycle",
            lambda: self._full_render_cycle(system_info, metrics, history),
            iterations=self.iterations,
        )

    async def _benchmark_async_operation(
        self,
        name: str,
        operation: callable,
        iterations: int,
    ) -> None:
        """Benchmark an async operation with profiling."""
        times = []
        all_stats = []

        for i in range(iterations):
            with Profiler(f"{name}_iteration_{i}") as profiler:
                await operation()

            elapsed = profiler.get_elapsed_time()
            times.append(elapsed)
            stats = profiler.get_stats()
            all_stats.append(stats)

        # Aggregate results
        result = BenchmarkResult(
            name=name,
            total_time=sum(times),
            call_count=iterations,
            avg_time=sum(times) / iterations,
            min_time=min(times),
            max_time=max(times),
            total_calls=sum(s.total_calls for s in all_stats),
            primitive_calls=sum(s.prim_calls for s in all_stats),
            profile_stats=all_stats[-1],  # Keep last run's stats for analysis
        )

        self.results[name] = result

    async def _benchmark_sync_operation(
        self,
        name: str,
        operation: callable,
        iterations: int,
    ) -> None:
        """Benchmark a synchronous operation with profiling."""
        times = []
        all_stats = []

        for i in range(iterations):
            with Profiler(f"{name}_iteration_{i}") as profiler:
                operation()

            elapsed = profiler.get_elapsed_time()
            times.append(elapsed)
            stats = profiler.get_stats()
            all_stats.append(stats)

        # Aggregate results
        result = BenchmarkResult(
            name=name,
            total_time=sum(times),
            call_count=iterations,
            avg_time=sum(times) / iterations,
            min_time=min(times),
            max_time=max(times),
            total_calls=sum(s.total_calls for s in all_stats),
            primitive_calls=sum(s.prim_calls for s in all_stats),
            profile_stats=all_stats[-1],
        )

        self.results[name] = result

    # Helper methods for benchmarking specific operations
    async def _collect_system_info(self) -> None:
        """Collect system information."""
        collector = SystemInfoCollector()
        await collector.collect()

    async def _collect_powermetrics(self) -> None:
        """Collect powermetrics data."""
        collector = PowermetricsCollector()
        await collector.collect(duration=METRICS_COLLECTION_DURATION)

    async def _full_backend_cycle(self) -> None:
        """Simulate a full backend collection cycle."""
        collector = PowermetricsCollector()
        history = MetricsHistory()
        metrics = await collector.collect(duration=METRICS_COLLECTION_DURATION)
        history.add(metrics)

    async def _full_render_cycle(self, system_info, metrics, history) -> None:
        """Simulate a full render cycle."""
        layout = create_layout(system_info, metrics, history)
        # Simulate rendering without actually displaying
        _ = layout

    def generate_function_stats(self, benchmark_name: str, top_n: int = 20) -> list[FunctionStats]:
        """Extract top N function statistics from benchmark results."""
        if benchmark_name not in self.results:
            return []

        result = self.results[benchmark_name]
        if not result.profile_stats:
            return []

        stats = result.profile_stats
        function_stats = []

        for func_key, (cc, _nc, tt, ct, _callers) in stats.stats.items():
            filename, line, func_name = func_key

            # Filter out built-in and standard library functions for cleaner output
            if "<" in filename or "site-packages" in filename:
                continue

            function_stats.append(
                FunctionStats(
                    function_name=func_name,
                    filename=filename.replace(sys.prefix, ""),
                    line_number=line,
                    call_count=cc,
                    total_time=tt,
                    cumulative_time=ct,
                    time_per_call=tt / cc if cc > 0 else 0,
                    cumulative_per_call=ct / cc if cc > 0 else 0,
                ),
            )

        # Sort by cumulative time (most impactful functions first)
        function_stats.sort(key=lambda x: x.cumulative_time, reverse=True)
        return function_stats[:top_n]

    def build_call_tree_text(self, benchmark_name: str, max_depth: int = 4) -> str:
        """Build a text-based call tree for the benchmark."""
        if benchmark_name not in self.results:
            return ""

        result = self.results[benchmark_name]
        if not result.profile_stats:
            return ""

        stats = result.profile_stats

        # Find the root function
        root_functions = []
        benchmark_funcs = [
            "_collect_system_info",
            "_collect_powermetrics",
            "_full_backend_cycle",
            "_full_render_cycle",
        ]
        for func_key, (_cc, _nc, _tt, ct, callers) in stats.stats.items():
            filename, _line, func_name = func_key
            if not callers or ("<" in filename):
                continue
            if "benchmark" in func_name.lower() or func_name in benchmark_funcs:
                root_functions.append((func_key, ct))

        if not root_functions:
            sorted_funcs = sorted(stats.stats.items(), key=lambda x: x[1][3], reverse=True)
            if sorted_funcs:
                root_functions = [(sorted_funcs[0][0], sorted_funcs[0][1][3])]

        if not root_functions:
            return ""

        root_key, root_time = max(root_functions, key=lambda x: x[1])
        _filename, _line, func_name = root_key
        
        lines = [f"**{func_name}** ({root_time:.4f}s)"]
        self._add_call_tree_text(lines, root_key, stats, max_depth, set(), 0, "")
        return "\n".join(lines)

    def _add_call_tree_text(
        self,
        lines: list[str],
        func_key: tuple,
        stats: pstats.Stats,
        max_depth: int,
        visited: set,
        current_depth: int,
        prefix: str,
    ) -> None:
        """Recursively add children to the text call tree."""
        if current_depth >= max_depth or func_key in visited:
            return

        visited.add(func_key)

        if func_key not in stats.stats:
            return

        _cc, _nc, _tt, ct, _callers = stats.stats[func_key]

        # Find functions called by this function
        callees = {}
        for other_key, (_occ, _onc, _ott, other_ct, other_callers) in stats.stats.items():
            if func_key in other_callers:
                callees[other_key] = other_ct

        # Sort by cumulative time and take top callees
        sorted_callees = sorted(callees.items(), key=lambda x: x[1], reverse=True)[:10]

        for i, (callee_key, callee_time) in enumerate(sorted_callees):
            filename, _line, func_name = callee_key

            if "<" in filename or "site-packages" in filename:
                continue

            percentage = (callee_time / ct * 100) if ct > 0 else 0
            is_last = i == len(sorted_callees) - 1
            connector = "└── " if is_last else "├── "
            
            lines.append(f"{prefix}{connector}{func_name} ({callee_time:.4f}s, {percentage:.1f}%)")
            
            new_prefix = prefix + ("    " if is_last else "│   ")
            self._add_call_tree_text(
                lines,
                callee_key,
                stats,
                max_depth,
                visited,
                current_depth + 1,
                new_prefix,
            )

    def generate_report(self) -> str:
        """Generate a comprehensive markdown report."""
        md_lines = ["# Mactop Benchmark Report\n"]

        # Overall Summary
        md_lines.append("## Summary\n")
        md_lines.append("| Operation | Iterations | Avg Time | Min Time | Max Time | Total Calls |")
        md_lines.append("|-----------|------------|----------|----------|----------|-------------|")

        for name, result in self.results.items():
            md_lines.append(
                f"| {name} | {result.call_count} | "
                f"{result.avg_time*1000:.2f}ms | {result.min_time*1000:.2f}ms | "
                f"{result.max_time*1000:.2f}ms | {result.total_calls} |",
            )

        md_lines.append("\n")

        # Backend Stats
        md_lines.append("## Backend Performance\n")
        backend_ops = [
            k for k in self.results
            if "Backend" in k or "System Info" in k or "Powermetrics" in k
        ]

        for op in backend_ops:
            result = self.results[op]
            md_lines.append(f"### {op}\n")
            md_lines.append(f"- **Average Time**: {result.avg_time*1000:.2f}ms")
            md_lines.append(f"- **Min/Max**: {result.min_time*1000:.2f}ms / {result.max_time*1000:.2f}ms")
            md_lines.append(f"- **Total Function Calls**: {result.total_calls}")
            md_lines.append(f"- **Primitive Calls**: {result.primitive_calls}")
            md_lines.append("\n")

            # Function-level stats
            func_stats = self.generate_function_stats(op, top_n=15)
            if func_stats:
                md_lines.append("#### Top Functions by Cumulative Time\n")
                md_lines.append("| Function | Calls | Total Time | Cumulative | Time/Call |")
                md_lines.append("|----------|-------|------------|------------|-----------|")

                for fs in func_stats:
                    md_lines.append(
                        f"| `{fs.function_name}` | {fs.call_count} | "
                        f"{fs.total_time*1000:.2f}ms | {fs.cumulative_time*1000:.2f}ms | "
                        f"{fs.time_per_call*1000:.4f}ms |"
                    )

                md_lines.append("\n")

        # TUI Stats
        md_lines.append("## TUI Performance\n")
        tui_ops = [k for k in self.results if "Layout" in k or "Render" in k]

        for op in tui_ops:
            result = self.results[op]
            md_lines.append(f"### {op}\n")
            md_lines.append(f"- **Average Time**: {result.avg_time*1000:.2f}ms")
            md_lines.append(f"- **Min/Max**: {result.min_time*1000:.2f}ms / {result.max_time*1000:.2f}ms")
            md_lines.append(f"- **Total Function Calls**: {result.total_calls}")
            md_lines.append(f"- **Primitive Calls**: {result.primitive_calls}")
            md_lines.append("\n")

            # Function-level stats
            func_stats = self.generate_function_stats(op, top_n=15)
            if func_stats:
                md_lines.append("#### Top Functions by Cumulative Time\n")
                md_lines.append("| Function | Calls | Total Time | Cumulative | Time/Call |")
                md_lines.append("|----------|-------|------------|------------|-----------|")

                for fs in func_stats:
                    md_lines.append(
                        f"| `{fs.function_name}` | {fs.call_count} | "
                        f"{fs.total_time*1000:.2f}ms | {fs.cumulative_time*1000:.2f}ms | "
                        f"{fs.time_per_call*1000:.4f}ms |",
                    )

                md_lines.append("\n")

        # Performance Insights
        md_lines.append("## Performance Insights\n")

        # Calculate throughput
        if "Powermetrics Collection" in self.results:
            pm_result = self.results["Powermetrics Collection"]
            throughput = 1.0 / pm_result.avg_time
            md_lines.append(f"- **Backend Throughput**: {throughput:.2f} metrics/second")

        if "Layout Creation" in self.results:
            layout_result = self.results["Layout Creation"]
            render_throughput = 1.0 / layout_result.avg_time
            md_lines.append(f"- **TUI Render Throughput**: {render_throughput:.2f} renders/second")
            md_lines.append(f"- **Maximum FPS**: {min(render_throughput, 60):.2f} (capped at 60)")

        md_lines.append("\n")

        # Bottleneck analysis
        md_lines.append("## Bottleneck Analysis\n")

        slowest = max(self.results.values(), key=lambda x: x.avg_time)
        md_lines.append(f"- **Slowest Operation**: {slowest.name} ({slowest.avg_time*1000:.2f}ms avg)")

        # Find most called functions across all benchmarks
        all_func_calls = {}
        for _name, result in self.results.items():
            if result.profile_stats:
                for func_key, (cc, _nc, _tt, _ct, _callers) in result.profile_stats.stats.items():
                    if func_key not in all_func_calls:
                        all_func_calls[func_key] = 0
                    all_func_calls[func_key] += cc

        if all_func_calls:
            most_called = max(all_func_calls.items(), key=lambda x: x[1])
            func_key, call_count = most_called
            filename, line, func_name = func_key
            if "<" not in filename:
                md_lines.append(f"- **Most Called Function**: `{func_name}` ({call_count:,} calls)")

        md_lines.append("\n")

        # Call Trees
        md_lines.append("## Call Trees\n")
        for name in self.results:
            tree_text = self.build_call_tree_text(name, max_depth=4)
            if tree_text:
                md_lines.append(f"### {name}\n")
                md_lines.append("```")
                md_lines.append(tree_text)
                md_lines.append("```\n")

        return "\n".join(md_lines)


async def run_benchmark(iterations: int = 10) -> None:
    """Run comprehensive benchmarking suite."""
    print("\n" + "=" * 50)
    print("   Mactop Benchmark & Profiling Suite")
    print("=" * 50 + "\n")

    runner = BenchmarkRunner(iterations=iterations)

    try:
        # Run backend benchmarks
        await runner.benchmark_backend()

        # Run TUI benchmarks
        await runner.benchmark_tui()

        # Generate and output raw markdown report
        print("\nGenerating Report...\n")
        print("=" * 50)
        print("MARKDOWN OUTPUT (copy below)")
        print("=" * 50 + "\n")
        
        report = runner.generate_report()
        print(report)
        
        print("\n" + "=" * 50)
        print("END OF MARKDOWN OUTPUT")
        print("=" * 50)

    except KeyboardInterrupt:
        print("\nBenchmark interrupted by user")
    except Exception as e:
        print(f"\nBenchmark error: {e}")
        raise


if __name__ == "__main__":
    from .logger import get_logger

    log = get_logger()
    iterations = 10
    if len(sys.argv) > 1:
        try:
            iterations = int(sys.argv[1])
        except ValueError:
            log.warning("Invalid iteration count: %s, using default: 10", sys.argv[1])

    asyncio.run(run_benchmark(iterations=iterations))
