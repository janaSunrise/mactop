from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class SystemInfo:
    chip: str
    cpu_cores: int
    p_cores: int  # performance cores
    e_cores: int  # efficiency cores
    gpu_cores: int


@dataclass(slots=True, frozen=True)
class CPUCoreMetrics:
    """
    M-series Macs have heterogeneous cores (E-cores and P-cores).
    Each core can operate at different frequencies independently.
    """

    cpu_id: int  # Core ID
    freq_mhz: float
    usage_percent: float  # Active usage percentage


@dataclass(slots=True)
class CPUClusterMetrics:
    """
    M-series organizes cores into clusters:
    - E-Cluster: Efficiency cores (low power, lower performance)
    - P0-Cluster, P1-Cluster: Performance cores (high power, high performance)
    """

    name: str  # "E", "P0", "P1". Strip the "-Cluster" suffix
    freq_mhz: float
    usage_percent: float
    online_ratio: float  # Proportion of cores online (1.0 = all online)
    cores: list[CPUCoreMetrics]


@dataclass(slots=True)
class CPUMetrics:
    clusters: list[CPUClusterMetrics]  # All CPU clusters (E, P0, P1)


@dataclass(slots=True, frozen=True)
class SoftwareRequestedState:
    """
    GPU Power State requested by software

    macOS can request specific GPU power states (P-states):
    - P1: Lowest power, idle
    - P2-P5: Increasing performance levels
    - P6: Maximum performance
    """

    state: str  # "P1", "P2", "P3", "P4", "P5", "P6"
    used_ratio: float  # Proportion of time in this state


@dataclass(slots=True)
class GPUMetrics:
    freq_mhz: float
    usage_percent: float
    sw_requested_states: list[SoftwareRequestedState]  # Power states requested by OS


@dataclass(slots=True, frozen=True)
class PowerMetrics:
    cpu_power_mw: float
    gpu_power_mw: float
    ane_power_mw: float
    combined_power_mw: float  # Total package power (CPU + GPU + ANE)


@dataclass(slots=True)
class SystemMetrics:
    cpu: CPUMetrics
    gpu: GPUMetrics
    power: PowerMetrics
    thermal_pressure: str  # "Nominal", "Light", "Moderate", "Heavy", "Critical"
