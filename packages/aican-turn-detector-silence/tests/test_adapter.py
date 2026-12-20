import pytest
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.turn_detector_conformance import TurnDetectorConformance
from aican_turn_detector_silence.adapter import SilenceTurnDetectorAdapter
from aican_turn_detector_silence.implementation.silence.detector import Silence

pytestmark = pytest.mark.anyio

NOTHING: Section = {}


class TestSilenceConforms(TurnDetectorConformance, AdapterConformance):
    @pytest.fixture
    def turn_detector_adapter(self) -> SilenceTurnDetectorAdapter:
        return SilenceTurnDetectorAdapter()

    @pytest.fixture
    def turn_detector_section(self) -> Section:
        return NOTHING

    @pytest.fixture
    def adapter(self, turn_detector_adapter: SilenceTurnDetectorAdapter) -> SilenceTurnDetectorAdapter:
        return turn_detector_adapter

    @pytest.fixture
    def section(self, turn_detector_section: Section) -> Section:
        return turn_detector_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


async def test_the_detector_opened_ends_a_sentence_by_silence_alone() -> None:
    async with SilenceTurnDetectorAdapter().opened(NOTHING, context("end_of_turn", NOTHING)) as detector:
        assert isinstance(detector, Silence)


def test_it_is_available_everywhere() -> None:
    assert SilenceTurnDetectorAdapter().available()


def test_a_setting_given_to_it_is_a_problem() -> None:
    problems = SilenceTurnDetectorAdapter().problems({"turn_threshold": 0.5})
    assert [problem.detail for problem in problems] == ["turn_threshold"]
