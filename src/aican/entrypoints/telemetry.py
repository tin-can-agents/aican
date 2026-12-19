from typing import TYPE_CHECKING, Final, assert_never

from aican_telemetry_sink.discovery import telemetry_sink_adapter
from aican_telemetry_sink.reports import (
    Acknowledged,
    AcknowledgementChosen,
    AudioStalled,
    Counted,
    FinishedTurn,
    Forwarded,
    Span,
    Understood,
    Unsaid,
)
from aican_telemetry_sink.settings import ATTRIBUTES

from aican.entrypoints.adapters import adapter_of, context_of, section_of
from aican.entrypoints.lifecycle import published
from aican.features.conversation.domain import turn_trace

if TYPE_CHECKING:
    from collections.abc import Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Publish
    from aican_telemetry_sink.ports import Telemetry
    from aican_telemetry_sink.reports import Report

    from aican.configuration.settings import TelemetrySettings

TELEMETRY: Final = "telemetry"


def _turn(turn: turn_trace.FinishedTurn) -> FinishedTurn:
    return FinishedTurn(
        start=turn.start,
        end=turn.end,
        steps=tuple(
            Span(name=step.name, start=step.start, end=step.end, attributes=step.attributes) for step in turn.steps
        ),
        interrupted=turn.interrupted,
        response=turn.response,
    )


def _forwarded(report: turn_trace.Forwarded) -> Forwarded:
    understood = report.understood
    return Forwarded(
        text=report.text,
        interrupted=report.interrupted,
        understood=Understood(route=understood.route, ranking=understood.ranking, fallback=understood.fallback),
        voice_end=report.voice_end,
        at=report.at,
    )


def _chosen(report: turn_trace.AcknowledgementChosen) -> AcknowledgementChosen:
    return AcknowledgementChosen(
        words=report.words,
        sentence=report.sentence,
        source=report.source,
        reason=report.reason,
        phrasing=report.phrasing,
        voicing=report.voicing,
        waited=report.waited,
        at=report.at,
    )


def _event(
    report: turn_trace.Forwarded | turn_trace.Acknowledged | turn_trace.AcknowledgementChosen | turn_trace.Unsaid,
) -> Report:
    match report:
        case turn_trace.Forwarded():
            return _forwarded(report)
        case turn_trace.Acknowledged(sentence=sentence, words=words, at=at):
            return Acknowledged(sentence=sentence, words=words, at=at)
        case turn_trace.AcknowledgementChosen():
            return _chosen(report)
        case turn_trace.Unsaid(said=said, written=written, ratio=ratio, floor=floor, text=text, at=at):
            return Unsaid(said=said, written=written, ratio=ratio, floor=floor, text=text, at=at)
        case _:
            assert_never(report)


def told(report: turn_trace.Report) -> Report:
    match report:
        case turn_trace.FinishedTurn():
            return _turn(report)
        case turn_trace.Counted(name=name):
            return Counted(name=name)
        case turn_trace.AudioStalled(waited=waited):
            return AudioStalled(waited=waited)
        case _:
            return _event(report)


def opened_telemetry(
    settings: TelemetrySettings, attributes: Mapping[str, str | float | bool], publish: Publish
) -> AbstractAsyncContextManager[Telemetry]:
    adapter = adapter_of(telemetry_sink_adapter, settings, "telemetry")
    section = {**section_of(settings), ATTRIBUTES: dict(attributes)}
    return published(TELEMETRY, adapter.opened(section, context_of(TELEMETRY, publish, lambda: section)), publish)
