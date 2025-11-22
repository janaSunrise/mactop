from collections import deque
from functools import cached_property

from app.config import HISTORY_MAXLEN
from app.lib.parser import SystemMetrics


class MetricsHistory:
    __slots__ = (
        "_e_core_idx",
        "_initialised",
        "_p_core_indices",
        "ane_power",
        "cpu_e_usage",
        "cpu_p_usage",
        "cpu_power",
        "gpu_power",
        "gpu_usage",
        "total_power",
        "total_power_sum",
    )

    def __init__(self, maxlen: int = HISTORY_MAXLEN) -> None:
        self.cpu_e_usage: deque[float] = deque(maxlen=maxlen)
        self.cpu_p_usage: deque[float] = deque(maxlen=maxlen)
        self.gpu_usage: deque[float] = deque(maxlen=maxlen)
        self.cpu_power: deque[float] = deque(maxlen=maxlen)
        self.gpu_power: deque[float] = deque(maxlen=maxlen)
        self.ane_power: deque[float] = deque(maxlen=maxlen)
        self.total_power: deque[float] = deque(maxlen=maxlen)

        self.total_power_sum: float = 0.0

        # Cache cluster indices
        self._initialised = False
        self._e_core_idx: int | None = None
        self._p_core_indices: list[int] = []

    def add(self, metrics: SystemMetrics) -> None:
        # Initialise cache
        if not self._initialised:
            p_indices: list[int] = []

            for idx, cluster in enumerate(metrics.cpu.clusters):
                if cluster.name == "E":
                    self._e_core_idx = idx
                elif cluster.name.startswith("P"):
                    p_indices.append(idx)

            self._p_core_indices = p_indices
            self._initialised = True

        # Use cached indices to access clusters
        e_cluster = metrics.cpu.clusters[self._e_core_idx] if self._e_core_idx is not None else None
        p_clusters = [metrics.cpu.clusters[idx] for idx in self._p_core_indices] if self._p_core_indices else []

        e_usage = e_cluster.usage_percent if e_cluster else 0.0
        p_usage = sum(c.usage_percent for c in p_clusters) / len(p_clusters) if p_clusters else 0.0

        self.cpu_e_usage.append(e_usage)
        self.cpu_p_usage.append(p_usage)
        self.gpu_usage.append(metrics.gpu.usage_percent)
        self.cpu_power.append(metrics.power.cpu_power_w)
        self.gpu_power.append(metrics.power.gpu_power_w)
        self.ane_power.append(metrics.power.ane_power_w)

        # Handle deque maxlen for running sum
        if len(self.total_power) == self.total_power.maxlen:
            self.total_power_sum -= self.total_power[0]

        self.total_power.append(metrics.power.combined_power_w)
        self.total_power_sum += metrics.power.combined_power_w

    @cached_property
    def total_power_avg(self) -> float:
        return self.total_power_sum / len(self.total_power) if self.total_power else 0.0

    @cached_property
    def total_power_max(self) -> float:
        return max(self.total_power) if self.total_power else 0.0
