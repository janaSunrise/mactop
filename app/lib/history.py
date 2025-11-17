from collections import deque

from app.config import HISTORY_MAXLEN
from app.lib.parser import CPUClusterMetrics, SystemMetrics


class MetricsHistory:
    __slots__ = (
        "cpu_e_usage",
        "cpu_p_usage",
        "gpu_usage",
        "cpu_power",
        "gpu_power",
        "ane_power",
        "total_power",
        "_e_cluster_idx",
        "_p_cluster_idxs",
        "_mw_to_w",
        "_initialized",
    )

    MW_TO_W: float = 0.001  # Milliwatts to watts conversion factor

    def __init__(self, maxlen: int = HISTORY_MAXLEN) -> None:
        self.cpu_e_usage = deque(maxlen=maxlen)
        self.cpu_p_usage = deque(maxlen=maxlen)
        self.gpu_usage = deque(maxlen=maxlen)
        self.cpu_power = deque(maxlen=maxlen)
        self.gpu_power = deque(maxlen=maxlen)
        self.ane_power = deque(maxlen=maxlen)
        self.total_power = deque(maxlen=maxlen)

        self._initialized: bool = False
        self._e_cluster_idx: int = -1  # E cluster idx
        self._p_cluster_idxs: tuple[int, ...] = ()  # P clusters idxs

    def add(self, metrics: SystemMetrics) -> None:
        """Add metrics to history.

        On first call, caches cluster indices for faster lookups.
        """
        clusters = metrics.cpu.clusters

        # Initialize cluster index cache on first call
        if not self._initialized:
            self._initialize_cluster_cache(clusters)

        e_usage = clusters[self._e_cluster_idx].usage_percent if self._e_cluster_idx >= 0 else 0.0

        if self._p_cluster_idxs:
            p_usage = sum(clusters[i].usage_percent for i in self._p_cluster_idxs) / len(self._p_cluster_idxs)
        else:
            p_usage = 0.0

        power = metrics.power
        cpu_power_w = power.cpu_power_mw * self.MW_TO_W
        gpu_power_w = power.gpu_power_mw * self.MW_TO_W
        ane_power_w = power.ane_power_mw * self.MW_TO_W
        total_power_w = power.combined_power_mw * self.MW_TO_W

        self.cpu_e_usage.append(e_usage)
        self.cpu_p_usage.append(p_usage)
        self.gpu_usage.append(metrics.gpu.usage_percent)
        self.cpu_power.append(cpu_power_w)
        self.gpu_power.append(gpu_power_w)
        self.ane_power.append(ane_power_w)
        self.total_power.append(total_power_w)

    def _initialize_cluster_cache(self, clusters: list[CPUClusterMetrics]) -> None:
        e_idx = -1
        p_indices = []

        for i, cluster in enumerate(clusters):
            if cluster.name == "E":
                e_idx = i
            elif cluster.name.startswith("P"):
                p_indices.append(i)

        self._initialized = True
        self._e_cluster_idx = e_idx
        self._p_cluster_idxs = tuple(p_indices)
