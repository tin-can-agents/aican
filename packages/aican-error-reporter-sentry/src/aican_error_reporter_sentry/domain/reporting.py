from dataclasses import dataclass
from typing import Final, override

from aican_error_reporter.ports import ErrorReporter

SENTRY: Final = "Sentry"


@dataclass(frozen=True, slots=True)
class Reporting(ErrorReporter):
    to: str | None

    @property
    @override
    def destination(self) -> str | None:
        return self.to


def reporting(dsn: str | None) -> Reporting:
    return Reporting(SENTRY if dsn else None)
