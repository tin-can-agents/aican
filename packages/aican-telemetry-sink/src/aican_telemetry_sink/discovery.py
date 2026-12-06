from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_telemetry_sink.ports import TelemetrySinkAdapter

GROUP: Final = "aican.telemetry_sinks"


def telemetry_sink_adapter(name: str, /) -> TelemetrySinkAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, TelemetrySinkAdapter)


def telemetry_sink_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
