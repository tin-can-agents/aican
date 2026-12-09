from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_error_reporter.ports import ErrorReporterAdapter

GROUP: Final = "aican.error_reporters"


def error_reporter_adapter(name: str, /) -> ErrorReporterAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, ErrorReporterAdapter)


def error_reporter_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
