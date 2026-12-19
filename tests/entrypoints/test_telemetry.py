from pathlib import Path

import pytest
from aican_kernel.bus import Bus
from aican_telemetry_sink import reports

from aican.configuration.settings import TelemetrySettings
from aican.entrypoints.telemetry import opened_telemetry, told
from aican.features.conversation.domain.turn_trace import (
    Acknowledged,
    AcknowledgementChosen,
    AudioStalled,
    Counted,
    FinishedTurn,
    Forwarded,
    Report,
    Span,
    Understood,
    Unsaid,
)

pytestmark = pytest.mark.anyio

TRANSLATED: tuple[tuple[Report, reports.Report], ...] = (
    (
        FinishedTurn(
            start=1.0,
            end=2.0,
            steps=(Span(name="settle", start=1.0, end=1.5, attributes=(("rank", 0),)),),
            interrupted=True,
            response=0.5,
        ),
        reports.FinishedTurn(
            start=1.0,
            end=2.0,
            steps=(reports.Span(name="settle", start=1.0, end=1.5, attributes=(("rank", 0),)),),
            interrupted=True,
            response=0.5,
        ),
    ),
    (Counted(name="interruption"), reports.Counted(name="interruption")),
    (
        Forwarded(
            text="Where are we?",
            interrupted=True,
            understood=Understood(route="question", ranking=(("question", 0.8),), fallback=None),
            voice_end=1.0,
            at=2.0,
        ),
        reports.Forwarded(
            text="Where are we?",
            interrupted=True,
            understood=reports.Understood(route="question", ranking=(("question", 0.8),), fallback=None),
            voice_end=1.0,
            at=2.0,
        ),
    ),
    (
        Acknowledged(sentence="Let me see.", words="Where are we?", at=2.0),
        reports.Acknowledged(sentence="Let me see.", words="Where are we?", at=2.0),
    ),
    (
        AcknowledgementChosen(
            words="Where are we?",
            sentence="Looking.",
            source="phrased",
            reason="late",
            phrasing=0.1,
            voicing=0.2,
            waited=0.3,
            at=2.0,
        ),
        reports.AcknowledgementChosen(
            words="Where are we?",
            sentence="Looking.",
            source="phrased",
            reason="late",
            phrasing=0.1,
            voicing=0.2,
            waited=0.3,
            at=2.0,
        ),
    ),
    (AudioStalled(waited=0.25), reports.AudioStalled(waited=0.25)),
    (
        Unsaid(said=4, written=150, ratio=3, floor=120, text="A long list.", at=2.0),
        reports.Unsaid(said=4, written=150, ratio=3, floor=120, text="A long list.", at=2.0),
    ),
)


@pytest.mark.parametrize(("report", "expected"), TRANSLATED)
def test_a_report_of_turn_taking_is_told_as_the_contracts_own(report: Report, expected: reports.Report) -> None:
    assert told(report) == expected


async def test_the_telemetry_of_the_settings_is_opened_with_the_attributes_of_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    settings = TelemetrySettings.model_validate(
        {"opentelemetry": {"directory": str(tmp_path), "minimum_severity": "trace"}}
    )
    async with opened_telemetry(settings, {"aican.language": "en"}, Bus(buffer=8).publish) as telemetry:
        telemetry(reports.Acknowledged(sentence="Let me see.", words="Where are we?", at=0.0))
    assert "aican.language" in (tmp_path / "logs.jsonl").read_text(encoding="utf-8")
