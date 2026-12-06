from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from aican_telemetry_sink.reports import Report


class Telemetry(Protocol):
    def __call__(self, report: Report, /) -> None: ...


@runtime_checkable
class TelemetrySinkAdapter(Adapter[Telemetry], Protocol): ...
