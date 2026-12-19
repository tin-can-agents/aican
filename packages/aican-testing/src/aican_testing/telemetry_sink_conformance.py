from typing import TYPE_CHECKING, ClassVar, Final

import pytest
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

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section
    from aican_telemetry_sink.ports import TelemetrySinkAdapter
    from aican_telemetry_sink.reports import Report

REPORTS: Final[tuple[Report, ...]] = (
    FinishedTurn(
        start=1.0,
        end=2.0,
        steps=(Span(name="settle", start=1.0, end=1.5, attributes=(("rank", 0),)),),
        interrupted=False,
        response=None,
    ),
    Counted(name="interruption"),
    Forwarded(
        text="Where are we?",
        interrupted=False,
        understood=Understood(route=None, ranking=(("question", 0.5),), fallback=None),
        voice_end=1.0,
        at=1.5,
    ),
    Acknowledged(sentence="Let me see.", words="Where are we?", at=2.0),
    AcknowledgementChosen(
        words="Where are we?",
        sentence=None,
        source="routed",
        reason=None,
        phrasing=None,
        voicing=None,
        waited=0.1,
        at=2.0,
    ),
    AudioStalled(waited=0.1),
    Unsaid(said=4, written=150, ratio=3, floor=120, text="A long list.", at=2.5),
)


class TelemetrySinkConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_every_setting_of_the_adapter_has_a_description(self, telemetry_sink_adapter: TelemetrySinkAdapter) -> None:
        nothing_wrong(undescribed(telemetry_sink_adapter))

    def test_the_settings_given_raise_no_problem(
        self, telemetry_sink_adapter: TelemetrySinkAdapter, telemetry_sink_section: Section
    ) -> None:
        nothing_wrong(problems(telemetry_sink_adapter, telemetry_sink_section))

    async def test_every_kind_of_report_is_taken(
        self, telemetry_sink_adapter: TelemetrySinkAdapter, telemetry_sink_section: Section
    ) -> None:
        async with telemetry_sink_adapter.opened(
            telemetry_sink_section, context("telemetry", telemetry_sink_section)
        ) as telemetry:
            for report in REPORTS:
                telemetry(report)
