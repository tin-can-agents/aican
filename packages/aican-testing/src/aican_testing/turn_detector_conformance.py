from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_turn_detector.ports import TurnDetectorAdapter

from aican_testing import samples
from aican_testing.conformance import context, not_a_probability, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section
    from aican_turn_detector.ports import TurnDetector

BRICK: Final = "end_of_turn"


def inconsistent(detector: TurnDetector) -> list[str]:
    given = [value is not None for value in (detector.short_pause, detector.unfinished_silence, detector.threshold)]
    if not any(given):
        return []
    if not all(given):
        return ["short_pause, unfinished_silence and threshold are all given or none of them is"]
    return [*_pauses(detector), *not_a_probability([detector.threshold or 0.0])]


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, TurnDetectorAdapter) else ["the adapter does not fill the port"]


def _pauses(detector: TurnDetector) -> list[str]:
    short, unfinished = detector.short_pause or 0.0, detector.unfinished_silence or 0.0
    if short <= 0.0:
        return ["short_pause is not a positive duration"]
    return [] if unfinished > short else ["unfinished_silence does not outlast short_pause"]


class TurnDetectorConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_the_adapter_fills_its_port(self, turn_detector_adapter: TurnDetectorAdapter) -> None:
        nothing_wrong(unfilled(turn_detector_adapter))

    def test_every_setting_of_the_adapter_has_a_description(self, turn_detector_adapter: TurnDetectorAdapter) -> None:
        nothing_wrong(undescribed(turn_detector_adapter))

    def test_the_settings_given_raise_no_problem(
        self, turn_detector_adapter: TurnDetectorAdapter, turn_detector_section: Section
    ) -> None:
        nothing_wrong(problems(turn_detector_adapter, turn_detector_section))

    async def test_the_pauses_and_the_threshold_are_given_together_and_make_sense(
        self, turn_detector_adapter: TurnDetectorAdapter, turn_detector_section: Section
    ) -> None:
        async with turn_detector_adapter.opened(
            turn_detector_section, context(BRICK, turn_detector_section)
        ) as detector:
            nothing_wrong(inconsistent(detector))

    async def test_what_a_second_of_a_tone_scores_is_a_probability(
        self, turn_detector_adapter: TurnDetectorAdapter, turn_detector_section: Section
    ) -> None:
        async with turn_detector_adapter.opened(
            turn_detector_section, context(BRICK, turn_detector_section)
        ) as detector:
            nothing_wrong(not_a_probability([detector.probability(samples.tone(1.0), samples.RATE)]))

    async def test_what_a_second_of_silence_scores_is_a_probability(
        self, turn_detector_adapter: TurnDetectorAdapter, turn_detector_section: Section
    ) -> None:
        async with turn_detector_adapter.opened(
            turn_detector_section, context(BRICK, turn_detector_section)
        ) as detector:
            nothing_wrong(not_a_probability([detector.probability(samples.silence(1.0), samples.RATE)]))
