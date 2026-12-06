import pytest
from aican_kernel.adapter import Section
from aican_testing.conformance import context
from aican_testing.turn_detector_conformance import TurnDetectorConformance
from aican_turn_detector_silence.adapter import SilenceTurnDetectorAdapter

pytestmark = pytest.mark.anyio

NOTHING: Section = {}


class TestSilenceConforms(TurnDetectorConformance):
    @pytest.fixture
    def turn_detector_adapter(self) -> SilenceTurnDetectorAdapter:
        return SilenceTurnDetectorAdapter()

    @pytest.fixture
    def turn_detector_section(self) -> Section:
        return NOTHING


async def test_it_asks_for_no_early_judgement() -> None:
    async with SilenceTurnDetectorAdapter().opened(NOTHING, context("end_of_turn")) as detector:
        assert (detector.short_pause, detector.unfinished_silence, detector.threshold) == (None, None, None)


async def test_it_never_finds_a_turn_finished() -> None:
    async with SilenceTurnDetectorAdapter().opened(NOTHING, context("end_of_turn")) as detector:
        assert detector.probability(bytes(1920), 48000) == 0.0


async def test_it_tells_the_telemetry_that_smart_turn_is_off() -> None:
    async with SilenceTurnDetectorAdapter().opened(NOTHING, context("end_of_turn")) as detector:
        assert detector.attributes == {"aican.hearing.smart_turn": False}


def test_it_is_available_everywhere() -> None:
    assert SilenceTurnDetectorAdapter().available()


def test_a_setting_given_to_it_is_a_problem() -> None:
    problems = SilenceTurnDetectorAdapter().problems({"turn_threshold": 0.5})
    assert [problem.detail for problem in problems] == ["turn_threshold"]
