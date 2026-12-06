from typing import Protocol, runtime_checkable

from aican_kernel.adapter import Adapter


class ErrorReporter(Protocol):
    @property
    def destination(self) -> str | None: ...


@runtime_checkable
class ErrorReporterAdapter(Adapter[ErrorReporter], Protocol): ...
