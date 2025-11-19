import asyncio
import plistlib
import re
from asyncio import subprocess as aio_subprocess
from collections.abc import AsyncGenerator, Sequence
from typing import TypedDict

from .parser import (
    CPUClusterMetrics,
    CPUCoreMetrics,
    CPUMetrics,
    GPUMetrics,
    PowerMetrics,
    SystemInfo,
    SystemMetrics,
)


# Types for the parsed plist data
class GPUMetricsDict(TypedDict):
    freq_hz: float
    idle_ratio: float


class CPUCoreMetricsDict(TypedDict):
    cpu: int  # cpu id
    freq_hz: float
    idle_ratio: float


class CPUClusterMetricsDict(TypedDict):
    name: str
    cpus: Sequence[CPUCoreMetricsDict]
    freq_hz: float
    idle_ratio: float


class CPUMetricsDict(TypedDict):
    clusters: Sequence[CPUClusterMetricsDict]


class Collector:
    async def run_command(self, command: list[str]) -> str:
        """Asynchronously execute a shell command and return stdout."""
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=aio_subprocess.PIPE,
            stderr=aio_subprocess.PIPE,
        )

        stdout, stderr = await process.communicate()

        if process.returncode != 0:
            err = stderr.decode().strip() if stderr else "Unknown error"
            raise RuntimeError(f"Command failed: {' '.join(command)} - {err}")

        return stdout.decode().strip()


class SystemInfoCollector(Collector):
    """Collects static system information about CPU/GPU configuration."""

    async def get_chip_name(self) -> str:
        try:
            return await self.run_command(["sysctl", "-n", "machdep.cpu.brand_string"])
        except RuntimeError as exc:
            raise RuntimeError("Could not determine chip name") from exc

    async def get_cpu_core_count(self) -> tuple[int, int, int]:
        try:
            result = await self.run_command(
                [
                    "sysctl",
                    "-n",
                    "hw.ncpu",
                    "hw.perflevel0.physicalcpu",
                    "hw.perflevel1.physicalcpu",
                ],
            )
            lines = result.strip().split("\n")

            return (
                int(lines[0]),  # total
                int(lines[1]),  # performance
                int(lines[2]),  # efficiency
            )

        except (ValueError, IndexError, RuntimeError) as exc:
            raise RuntimeError("Could not determine CPU core count") from exc

    async def get_gpu_core_count(self) -> int:
        try:
            gpu_data = await self.run_command(["system_profiler", "SPDisplaysDataType"])
            match = re.search(r"Total Number of Cores:\s*(\d+)", gpu_data)

            if match:
                return int(match.group(1))
        except RuntimeError:
            pass

        raise RuntimeError("Could not determine GPU core count")

    async def collect(self) -> SystemInfo:
        """Collect all system information concurrently.

        Uses `asyncio.gather` to run all queries in parallel.
        """
        chip, (cpu_cores, p_cores, e_cores), gpu_cores = await asyncio.gather(
            self.get_chip_name(),
            self.get_cpu_core_count(),
            self.get_gpu_core_count(),
        )

        return SystemInfo(chip, cpu_cores, p_cores, e_cores, gpu_cores)


class PowermetricsCollector:
    """Collects usage and power metrics using powermetrics."""

    MW_TO_W = 1.0 / 10_000.0
    HZ_TO_MHZ = 1.0 / 1_000_000.0

    async def collect(self, interval: float = 1.0) -> AsyncGenerator[SystemMetrics, None]:
        # fmt: off
        command = [
            "sudo", "powermetrics",
            "--samplers", "cpu_power,gpu_power,ane_power,thermal",
            "-i", str(int(interval * 1000)),  # seconds to ms
            "--format", "plist",
        ]
        # fmt: on

        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=aio_subprocess.PIPE,
            stderr=aio_subprocess.PIPE,
        )

        buffer = b""

        try:
            while True:
                if process.stdout is None:
                    break

                chunk = await process.stdout.read(4096)
                if not chunk:
                    break

                buffer += chunk

                while b"\0" in buffer:
                    data, buffer = buffer.split(b"\0", 1)
                    if not data:
                        continue

                    try:
                        yield self._parse_powermetrics_plist(data.decode("utf-8"))
                    except (UnicodeDecodeError, plistlib.InvalidFileException, ValueError, KeyError):
                        continue
        finally:
            try:
                process.terminate()
                await process.wait()
            except ProcessLookupError:
                pass

    def _parse_powermetrics_plist(self, plist_data: str) -> SystemMetrics:
        """Parse the plist XML output from powermetrics.

        This is kept synchronous since it's pure CPU-bound parsing with no I/O.
        Converting it to async would add overhead without benefit.
        """
        try:
            data = plistlib.loads(plist_data.encode("utf-8"))
        except (plistlib.InvalidFileException, ValueError, UnicodeDecodeError) as exc:
            raise RuntimeError("Failed to parse plist data") from exc

        processor = data["processor"]

        return SystemMetrics(
            cpu=self._parse_cpu_metrics(processor),
            gpu=self._parse_gpu_metrics(data["gpu"]),
            power=PowerMetrics(
                cpu_power_w=processor["cpu_power"] * self.MW_TO_W,
                gpu_power_w=processor["gpu_power"] * self.MW_TO_W,
                ane_power_w=processor["ane_power"] * self.MW_TO_W,
                combined_power_w=processor["combined_power"] * self.MW_TO_W,
            ),
        )

    def _parse_cpu_metrics(self, processor_metrics: CPUMetricsDict) -> CPUMetrics:
        return CPUMetrics(
            clusters=[self._parse_cluster(cluster_metrics) for cluster_metrics in processor_metrics["clusters"]],
        )

    def _parse_cluster(self, cluster_metrics: CPUClusterMetricsDict) -> CPUClusterMetrics:
        idle_ratio = cluster_metrics["idle_ratio"]
        freq_hz = cluster_metrics["freq_hz"]

        # Parse individual cores in this cluster
        cores = [self._parse_core(core_metrics) for core_metrics in cluster_metrics["cpus"]]

        return CPUClusterMetrics(
            name=cluster_metrics["name"].removesuffix("-Cluster"),
            freq_mhz=freq_hz * self.HZ_TO_MHZ,
            usage_percent=self._idle_to_usage_percent(idle_ratio),
            cores=cores,
        )

    def _parse_core(self, core_metrics: CPUCoreMetricsDict) -> CPUCoreMetrics:
        idle_ratio = core_metrics["idle_ratio"]
        freq_hz = core_metrics["freq_hz"]

        return CPUCoreMetrics(
            cpu_id=core_metrics["cpu"],
            freq_mhz=freq_hz * self.HZ_TO_MHZ,
            usage_percent=self._idle_to_usage_percent(idle_ratio),
        )

    def _parse_gpu_metrics(self, gpu_metrics: GPUMetricsDict) -> GPUMetrics:
        """Parse GPU metrics including frequency, usage, and power states."""
        idle_ratio = gpu_metrics["idle_ratio"]
        freq_hz = gpu_metrics["freq_hz"]

        return GPUMetrics(
            freq_mhz=freq_hz if freq_hz > 0 else 0.0,  # we don't need to convert this
            usage_percent=self._idle_to_usage_percent(idle_ratio),
        )

    @staticmethod
    def _idle_to_usage_percent(idle_ratio: float) -> float:
        """Convert idle ratio to usage percentage.

        Powermetrics reports idle_ratio (0.0 = busy, 1.0 = idle).
        We invert this to get usage_percent (0% = idle, 100% = fully busy).
        """
        return (1.0 - idle_ratio) * 100.0
