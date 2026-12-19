import logging
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, assert_never

from aican_rotation.daily import DailyFile
from aican_telemetry_sink.reports import (
    Acknowledged,
    AcknowledgementChosen,
    AudioStalled,
    Counted,
    FinishedTurn,
    Forwarded,
    Unsaid,
)
from opentelemetry import _logs, metrics, trace
from opentelemetry._logs import SeverityNumber
from opentelemetry.exporter.otlp.json.file import FileMetricExporter, FileSpanExporter
from opentelemetry.exporter.otlp.json.file._log_exporter import FileLogExporter
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from aican_telemetry_sink_opentelemetry.domain.attributes import (
    chosen_attributes,
    forwarded_attributes,
    played_attributes,
    turn_attributes,
    unsaid_attributes,
)
from aican_telemetry_sink_opentelemetry.domain.exports import exports_telemetry
from aican_telemetry_sink_opentelemetry.domain.moments import nanoseconds
from aican_telemetry_sink_opentelemetry.domain.severities import Severity, kept, severity_of
from aican_telemetry_sink_opentelemetry.implementation.opentelemetry.text import RotatingText

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Mapping
    from pathlib import Path
    from typing import IO

    from aican_telemetry_sink.reports import Report
    from opentelemetry._logs import Logger
    from opentelemetry._logs import LoggerProvider as AnyLoggerProvider
    from opentelemetry.metrics import Counter, Histogram, Meter
    from opentelemetry.metrics import MeterProvider as AnyMeterProvider
    from opentelemetry.trace import Tracer
    from opentelemetry.trace import TracerProvider as AnyTracerProvider
    from opentelemetry.util.types import AttributeValue

    from aican_telemetry_sink_opentelemetry.domain.severities import Event

logger = logging.getLogger(__name__)

NAME: Final = "aican"
FILES: Final = ("traces.jsonl", "metrics.jsonl", "logs.jsonl")


def epoch_of(clock: Callable[[], float]) -> Callable[[float], int]:
    offset = time.time_ns() - nanoseconds(clock())

    def to_epoch(at: float) -> int:
        return nanoseconds(at) + offset

    return to_epoch


def writing_to(
    traces: IO[str], measures: IO[str], logs: IO[str], attributes: Mapping[str, AttributeValue]
) -> tuple[TracerProvider, MeterProvider, LoggerProvider]:
    resource = Resource.create(dict(attributes))
    tracers = TracerProvider(resource=resource, shutdown_on_exit=False)
    tracers.add_span_processor(BatchSpanProcessor(FileSpanExporter(stream=traces)))
    meters = MeterProvider(
        resource=resource,
        metric_readers=[PeriodicExportingMetricReader(FileMetricExporter(stream=measures))],
        shutdown_on_exit=False,
    )
    loggers = LoggerProvider(resource=resource, shutdown_on_exit=False)
    loggers.add_log_record_processor(BatchLogRecordProcessor(FileLogExporter(stream=logs)))
    return tracers, meters, loggers


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenTelemetry:
    tracer: Tracer
    logger: Logger
    turns: Histogram
    steps: Histogram
    responses: Histogram
    events: Counter
    stalls: Histogram
    to_epoch: Callable[[float], int]
    minimum: Severity

    @classmethod
    def of(
        cls, tracer: Tracer, meter: Meter, logger: Logger, to_epoch: Callable[[float], int], minimum: Severity
    ) -> OpenTelemetry:
        return cls(
            tracer=tracer,
            logger=logger,
            turns=meter.create_histogram(
                f"{NAME}.turn.duration",
                unit="s",
                description="From the end of the speaker's voice to the end of the reply",
            ),
            steps=meter.create_histogram(f"{NAME}.step.duration", unit="s", description="Each step of a turn"),
            responses=meter.create_histogram(
                f"{NAME}.response.latency",
                unit="s",
                description="From the end of the speaker's voice to the first sound of the reply",
            ),
            events=meter.create_counter(f"{NAME}.events", description="Interruptions and sounds dismissed"),
            stalls=meter.create_histogram(
                f"{NAME}.audio.stall.duration", unit="s", description="Gaps in the speaker's audio reaching the bridge"
            ),
            to_epoch=to_epoch,
            minimum=minimum,
        )

    @classmethod
    def from_globals(cls, clock: Callable[[], float], minimum: Severity) -> OpenTelemetry:
        return cls.of(trace.get_tracer(NAME), metrics.get_meter(NAME), _logs.get_logger(NAME), epoch_of(clock), minimum)

    @classmethod
    def from_providers(
        cls,
        tracers: AnyTracerProvider,
        meters: AnyMeterProvider,
        loggers: AnyLoggerProvider,
        clock: Callable[[], float],
        minimum: Severity,
    ) -> OpenTelemetry:
        return cls.of(
            tracers.get_tracer(NAME), meters.get_meter(NAME), loggers.get_logger(NAME), epoch_of(clock), minimum
        )

    def _event(self, name: str, report: Event, attributes: Mapping[str, AttributeValue]) -> None:
        severity = severity_of(report)
        if not kept(severity, self.minimum):
            return
        self.logger.emit(
            timestamp=self.to_epoch(report.at),
            severity_number=SeverityNumber(severity.value),
            severity_text=severity.name,
            attributes=attributes,
            event_name=name,
        )

    def _trace(self, turn: FinishedTurn) -> None:
        root = self.tracer.start_span("turn", start_time=self.to_epoch(turn.start), attributes=turn_attributes(turn))
        context = trace.set_span_in_context(root)
        for each in turn.steps:
            span = self.tracer.start_span(
                each.name, context=context, start_time=self.to_epoch(each.start), attributes=dict(each.attributes)
            )
            span.end(end_time=self.to_epoch(each.end))
            self.steps.record(each.end - each.start, {"step": each.name})
        root.end(end_time=self.to_epoch(turn.end))
        self.turns.record(turn.end - turn.start, {"interrupted": turn.interrupted})
        if turn.response is not None:
            self.responses.record(turn.response)

    def __call__(self, report: Report, /) -> None:
        match report:
            case FinishedTurn():
                self._trace(report)
            case Counted(name=name):
                self.events.add(1, {"event": name})
            case Forwarded(voice_end=voice_end):
                self._event(
                    f"{NAME}.utterance.forwarded", report, forwarded_attributes(report, self.to_epoch(voice_end))
                )
            case Acknowledged():
                self._event(f"{NAME}.acknowledgement.played", report, played_attributes(report))
            case AcknowledgementChosen():
                self._event(f"{NAME}.acknowledgement.chosen", report, chosen_attributes(report))
            case AudioStalled(waited=waited):
                self.stalls.record(waited)
            case Unsaid():
                self._event(f"{NAME}.reminder.unsaid", report, unsaid_attributes(report))
            case _:
                assert_never(report)


@contextmanager
def opened_telemetry(
    clock: Callable[[], float],
    directory: Path,
    days: int,
    minimum: Severity,
    attributes: Mapping[str, AttributeValue],
) -> Generator[OpenTelemetry]:
    if exports_telemetry(os.environ):
        logger.info("telemetry exported over OTLP")
        yield OpenTelemetry.from_globals(clock, minimum)
        return
    directory.mkdir(parents=True, exist_ok=True)
    traces, measures, logs = (RotatingText(DailyFile(directory / name, kept=days)) for name in FILES)
    tracers, meters, loggers = writing_to(traces, measures, logs, {"service.name": NAME, **attributes})
    logger.info("telemetry written to %s", directory)
    try:
        yield OpenTelemetry.from_providers(tracers, meters, loggers, clock, minimum)
    finally:
        tracers.shutdown()
        meters.shutdown()
        loggers.shutdown()
        for file in (traces, measures, logs):
            file.close()
