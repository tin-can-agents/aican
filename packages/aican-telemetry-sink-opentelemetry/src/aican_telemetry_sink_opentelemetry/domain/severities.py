from enum import Enum
from typing import Literal

from aican_telemetry_sink.reports import Acknowledged, AcknowledgementChosen, Forwarded, Unsaid

type Level = Literal["trace", "debug", "info", "warn", "error", "fatal"]
type Event = Forwarded | Acknowledged | AcknowledgementChosen | Unsaid


class Severity(Enum):
    TRACE = 1
    DEBUG = 5
    INFO = 9
    WARN = 13
    ERROR = 17
    FATAL = 21


def severity_named(name: Level) -> Severity:
    return Severity[name.upper()]


def severity_of(report: Event) -> Severity:
    match report:
        case Unsaid():
            return Severity.DEBUG
        case _:
            return Severity.TRACE


def kept(severity: Severity, minimum: Severity) -> bool:
    return severity.value >= minimum.value
