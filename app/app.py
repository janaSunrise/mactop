from rich.console import Console
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table

from .lib.data import SystemInfoCollector, PowermetricsCollector


def system_info_panel(system_info) -> Panel:
    table = Table.grid(padding=(0, 1))
    table.add_column(justify="right", style="cyan")
    table.add_column(justify="left", style="white")

    table.add_row("Chip", system_info.chip)
    table.add_row("CPU Cores", f"{system_info.cpu_cores} ({system_info.p_cores}P + {system_info.e_cores}E)")
    table.add_row("GPU Cores", str(system_info.gpu_cores))

    return Panel(table, title="[bold bright_cyan]System Info[/bold bright_cyan]", border_style="cyan")


def cpu_panel(cpu_metrics) -> Panel:
    table = Table(show_header=True, header_style="bold magenta", box=None, padding=(0, 1))
    table.add_column("Cluster", style="cyan", justify="left")
    table.add_column("Freq (MHz)", justify="right", style="yellow")
    table.add_column("Usage (%)", justify="right", style="green")
    table.add_column("Active", justify="right", style="blue")

    for cluster in cpu_metrics.clusters:
        active_cores = int(cluster.online_ratio * len(cluster.cores))
        total_cores = len(cluster.cores)
        table.add_row(
            cluster.name,
            f"{cluster.freq_mhz:,.0f}",
            f"{cluster.usage_percent:.1f}",
            f"{active_cores}/{total_cores}"
        )

    return Panel(table, title="[bold bright_magenta]CPU[/bold bright_magenta]", border_style="magenta")


def gpu_panel(gpu_metrics) -> Panel:
    table = Table.grid(padding=(0, 1))
    table.add_column(justify="right", style="cyan")
    table.add_column(justify="left", style="white")

    table.add_row("Frequency", f"{gpu_metrics.freq_mhz:,.0f} MHz")
    table.add_row("Usage", f"{gpu_metrics.usage_percent:.1f}%")

    if gpu_metrics.sw_requested_states:
        active_states = [s for s in gpu_metrics.sw_requested_states if s.used_ratio > 0.01]
        if active_states:
            states_str = ", ".join([f"{s.state} ({s.used_ratio*100:.0f}%)" for s in active_states[:3]])
            table.add_row("Power States", states_str)

    return Panel(table, title="[bold bright_magenta]GPU[/bold bright_magenta]", border_style="magenta")


def power_panel(power_metrics, thermal_pressure) -> Panel:
    table = Table.grid(padding=(0, 1))
    table.add_column(justify="right", style="cyan")
    table.add_column(justify="left", style="white")

    table.add_row("CPU Power", f"{power_metrics.cpu_power_mw / 1000:.2f} W")
    table.add_row("GPU Power", f"{power_metrics.gpu_power_mw / 1000:.2f} W")
    table.add_row("ANE Power", f"{power_metrics.ane_power_mw / 1000:.2f} W")
    table.add_row("Combined Power", f"{power_metrics.combined_power_mw / 1000:.2f} W")

    thermal_color = {
        "Nominal": "green",
        "Light": "yellow",
        "Moderate": "orange",
        "Heavy": "red",
        "Critical": "bright_red"
    }.get(thermal_pressure, "white")

    table.add_row("Thermal Pressure", f"[{thermal_color}]{thermal_pressure}[/{thermal_color}]")

    return Panel(table, title="[bold bright_yellow]Power & Thermal[/bold bright_yellow]", border_style="yellow")


async def main():
    console = Console()

    with console.status("[bold green]Collecting system data...", spinner="dots"):
        sys_info_collector = SystemInfoCollector()
        power_collector = PowermetricsCollector()

        system_info = await sys_info_collector.collect()
        metrics = await power_collector.collect(duration=1.0)

    layout = Layout()
    layout.split_column(
        Layout(name="top", size=7),
        Layout(name="middle", size=10),
        Layout(name="bottom", size=11)
    )
    layout["middle"].split_row(
        Layout(name="cpu"),
        Layout(name="gpu")
    )

    layout["top"].update(system_info_panel(system_info))
    layout["cpu"].update(cpu_panel(metrics.cpu))
    layout["gpu"].update(gpu_panel(metrics.gpu))
    layout["bottom"].update(power_panel(metrics.power, metrics.thermal_pressure))

    console.clear()
    console.print(layout)
