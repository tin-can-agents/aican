from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_telemetry_sink.ports import TelemetrySinkAdapter

GROUP: Final = "aican.telemetry_sinks"


def telemetry_sink_adapter(name: str, /) -> TelemetrySinkAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, TelemetrySinkAdapter)


def telemetry_sink_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
