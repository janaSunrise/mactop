from collections import deque

from app.config import HISTORY_MAXLEN
from app.lib.parser import SystemMetrics


class MetricsHistory:
    __slots__ = ("ane_power", "cpu_e_usage", "cpu_p_usage", "cpu_power", "gpu_power", "gpu_usage", "total_power")

    def __init__(self, maxlen: int = HISTORY_MAXLEN) -> None:
        self.cpu_e_usage: deque[float] = deque(maxlen=maxlen)
        self.cpu_p_usage: deque[float] = deque(maxlen=maxlen)
        self.gpu_usage: deque[float] = deque(maxlen=maxlen)
        self.cpu_power: deque[float] = deque(maxlen=maxlen)
        self.gpu_power: deque[float] = deque(maxlen=maxlen)
        self.ane_power: deque[float] = deque(maxlen=maxlen)
        self.total_power: deque[float] = deque(maxlen=maxlen)

    def add(self, metrics: SystemMetrics) -> None:
        e_cluster = next((c for c in metrics.cpu.clusters if c.name == "E"), None)
        p_clusters = [c for c in metrics.cpu.clusters if c.name.startswith("P")]

        e_usage = e_cluster.usage_percent if e_cluster else 0.0
        p_usage = sum(c.usage_percent for c in p_clusters) / len(p_clusters) if p_clusters else 0.0

        self.cpu_e_usage.append(e_usage)
        self.cpu_p_usage.append(p_usage)
        self.gpu_usage.append(metrics.gpu.usage_percent)
        self.cpu_power.append(metrics.power.cpu_power_mw / 1000.0)
        self.gpu_power.append(metrics.power.gpu_power_mw / 1000.0)
        self.ane_power.append(metrics.power.ane_power_mw / 1000.0)
        self.total_power.append(metrics.power.combined_power_mw / 1000.0)
