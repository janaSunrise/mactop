import plistlib
import re
import asyncio
from asyncio import subprocess as aio_subprocess

from .parser import (
    SystemInfo,
    SystemMetrics,
    CPUMetrics,
    CPUClusterMetrics,
    CPUCoreMetrics,
    GPUMetrics,
    SoftwareRequestedState,
    PowerMetrics,
)


class Collector:
    async def run_command(self, command: list[str]) -> str:
        """
        Asynchronously execute a shell command and return stdout.

        Raises:
            RuntimeError: If the command fails or returns non-zero exit code
        """
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=aio_subprocess.PIPE,
                stderr=aio_subprocess.PIPE
            )

            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                error_msg = stderr.decode().strip() if stderr else "Unknown error"
                raise RuntimeError(
                    f"Command failed: {' '.join(command)} - {error_msg}"
                )

            return stdout.decode().strip()

        except Exception as e:
            raise RuntimeError(f"Command failed: {' '.join(command)} - {e}")

    async def collect(self):
        """Override in subclasses to implement data collection logic."""
        raise NotImplementedError


class SystemInfoCollector(Collector):
    """Collects static system information about CPU/GPU configuration."""

    async def get_chip_name(self) -> str:
        try:
            return await self.run_command(
                ["sysctl", "-n", "machdep.cpu.brand_string"]
            )
        except RuntimeError:
            pass

        raise RuntimeError("Could not determine chip name")

    async def get_cpu_core_count(self) -> int:
        try:
            cpu_cores = int(await self.run_command(["sysctl", "-n", "hw.ncpu"]))
            return cpu_cores
        except (ValueError, RuntimeError):
            raise RuntimeError("Could not determine CPU core count")

    async def get_performance_core_count(self) -> int:
        try:
            p_cores = int(
                await self.run_command(["sysctl", "-n", "hw.perflevel0.physicalcpu"])
            )
            return p_cores
        except (ValueError, RuntimeError):
            raise RuntimeError("Could not determine performance core count")

    async def get_efficiency_core_count(self) -> int:
        try:
            e_cores = int(
                await self.run_command(["sysctl", "-n", "hw.perflevel1.physicalcpu"])
            )
            return e_cores
        except (ValueError, RuntimeError):
            raise RuntimeError("Could not determine efficiency core count")

    async def get_gpu_core_count(self) -> int:
        try:
            gpu_data = await self.run_command(
                ["system_profiler", "SPDisplaysDataType"]
            )
            match = re.search(r"Total Number of Cores:\s*(\d+)", gpu_data)

            if match:
                gpu_cores = int(match.group(1))
                return gpu_cores
        except RuntimeError:
            pass

        raise RuntimeError("Could not determine GPU core count")

    async def collect(self) -> SystemInfo:
        """
        Collect all system information concurrently.

        Uses `asyncio.gather` to run all queries in parallel.
        """
        chip, cpu_cores, p_cores, e_cores, gpu_cores = await asyncio.gather(
            self.get_chip_name(),
            self.get_cpu_core_count(),
            self.get_performance_core_count(),
            self.get_efficiency_core_count(),
            self.get_gpu_core_count(),
        )

        return SystemInfo(chip, cpu_cores, p_cores, e_cores, gpu_cores)


class PowermetricsCollector(Collector):
    """
    Collects usage and power metrics using powermetrics.

    Powermetrics is a macOS utility that samples CPU/GPU frequency, usage,
    and power consumption. Requires sudo privileges.
    """

    async def collect(self, duration: float = 1.0) -> SystemMetrics:
        """
        Collect system metrics over a specified duration.

        This command requires sudo and will block for `duration` seconds
        while powermetrics samples the system. The await ensures other
        async tasks can run during this time.

        Args:
            duration: Sampling duration in seconds (default 1.0)
        """
        # fmt: off
        command = [
            "sudo", "powermetrics",
            "--samplers", "cpu_power,gpu_power,ane_power,thermal",
            "-n", "1",  # 1 sample
            "-i", str(int(duration * 1000)),  # seconds to ms
            "--format", "plist",
        ]
        # fmt: on

        try:
            result = await self.run_command(command)
            return self._parse_powermetrics_plist(result)
        except Exception as e:
            raise RuntimeError(f"Failed to collect powermetrics: {e}")

    def _parse_powermetrics_plist(self, plist_data: str) -> SystemMetrics:
        """
        Parse the plist XML output from powermetrics.

        This is kept synchronous since it's pure CPU-bound parsing with no I/O.
        Converting it to async would add overhead without benefit.

        Args:
            plist_data: XML plist string from powermetrics

        Returns:
            Parsed SystemMetrics object
        """
        try:
            data = plistlib.loads(plist_data.encode("utf-8"))
        except Exception as e:
            raise RuntimeError(f"Failed to parse plist data: {e}")

        processor = data["processor"]  # cpu stats

        power_metrics = PowerMetrics(
            cpu_power_mw=processor["cpu_power"],
            gpu_power_mw=processor["gpu_power"],
            ane_power_mw=processor["ane_power"],
            combined_power_mw=processor["combined_power"],
        )

        return SystemMetrics(
            cpu=self._parse_cpu_metrics(processor),
            gpu=self._parse_gpu_metrics(data["gpu"]),
            power=power_metrics,
            thermal_pressure=data["thermal_pressure"],
        )

    def _parse_cpu_metrics(self, processor_data: dict) -> CPUMetrics:
        """Parse CPU cluster and core metrics from processor data."""
        clusters_data = processor_data["clusters"]
        clusters = [self._parse_cluster(cluster_data) for cluster_data in clusters_data]

        return CPUMetrics(clusters=clusters)

    def _parse_cluster(self, cluster_data: dict) -> CPUClusterMetrics:
        """
        Parse metrics for a CPU cluster (e.g., Performance or Efficiency).

        Apple Silicon has heterogeneous cores grouped into clusters.
        Each cluster can run at different frequencies.
        """
        idle_ratio = cluster_data["idle_ratio"]
        freq_hz = cluster_data["freq_hz"]

        # Parse individual cores in this cluster
        cores_data = cluster_data["cpus"]
        cores = [self._parse_core(core_data) for core_data in cores_data]

        return CPUClusterMetrics(
            name=cluster_data["name"].removesuffix("-Cluster"),
            freq_mhz=freq_hz / 1_000_000.0,
            usage_percent=self._idle_to_usage_percent(idle_ratio),
            online_ratio=cluster_data["online_ratio"],
            cores=cores,
        )

    def _parse_core(self, core_data: dict) -> CPUCoreMetrics:
        """Parse metrics for an individual CPU core."""
        idle_ratio = core_data["idle_ratio"]
        freq_hz = core_data["freq_hz"]

        return CPUCoreMetrics(
            cpu_id=core_data["cpu"],
            freq_mhz=freq_hz / 1_000_000.0,
            usage_percent=self._idle_to_usage_percent(idle_ratio),
        )

    def _parse_gpu_metrics(self, gpu_data: dict) -> GPUMetrics:
        """
        Parse GPU metrics including frequency, usage, and power states.

        Software requested states show which GPU power states were active
        during the sampling period.
        """
        idle_ratio = gpu_data["idle_ratio"]
        freq_hz = gpu_data["freq_hz"]

        # Parse software requested states
        sw_states_data = gpu_data["sw_requested_state"]
        sw_requested_states = [
            SoftwareRequestedState(
                state=state_data["sw_req_state"],
                used_ratio=state_data["used_ratio"]
            )
            for state_data in sw_states_data
        ]

        return GPUMetrics(
            freq_mhz=freq_hz / 1_000_000.0 if freq_hz > 0 else 0.0,
            usage_percent=self._idle_to_usage_percent(idle_ratio),
            sw_requested_states=sw_requested_states,
        )

    def _idle_to_usage_percent(self, idle_ratio) -> float:
        """
        Convert idle ratio to usage percentage.

        Powermetrics reports idle_ratio (0.0 = busy, 1.0 = idle).
        We invert this to get usage_percent (0% = idle, 100% = fully busy).
        """
        return (1 - idle_ratio) * 100


# Example usage:
async def main():
    """Example of how to use the async collectors."""

    # Collect system info
    sys_info_collector = SystemInfoCollector()
    system_info = await sys_info_collector.collect()
    print(f"Chip: {system_info.chip}")
    print(f"Cores: {system_info.cpu_cores} "
          f"({system_info.p_cores}P + {system_info.e_cores}E)")
    print(f"GPU: {system_info.gpu_cores} cores")

    # Collect power metrics
    power_collector = PowermetricsCollector()
    metrics = await power_collector.collect(duration=1.0)
    print(f"\nCPU Power: {metrics.power.cpu_power_mw}mW")
    print(f"GPU Power: {metrics.power.gpu_power_mw}mW")


# Run the example
if __name__ == "__main__":
    asyncio.run(main())
