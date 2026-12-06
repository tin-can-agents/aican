from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_error_reporter.ports import ErrorReporterAdapter

GROUP: Final = "aican.error_reporters"


def error_reporter_adapter(name: str, /) -> ErrorReporterAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, ErrorReporterAdapter)


def error_reporter_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
