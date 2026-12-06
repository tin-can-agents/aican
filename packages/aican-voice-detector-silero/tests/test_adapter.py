from typing import cast

import pytest
from aican_kernel.adapter import Section
from aican_kernel.problems import Category
from aican_testing.conformance import context
from aican_testing.voice_detector_conformance import VoiceDetectorConformance
from aican_voice_detector_silero.adapter import SileroVoiceDetectorAdapter

pytestmark = pytest.mark.anyio


class TestSileroConforms(VoiceDetectorConformance):
    @pytest.fixture
    def voice_detector_adapter(self) -> SileroVoiceDetectorAdapter:
        return SileroVoiceDetectorAdapter()

    @pytest.fixture
    def voice_detector_section(self) -> Section:
        return {"voice_probability": 0.6}


def test_a_section_with_no_problem_gives_none() -> None:
    assert SileroVoiceDetectorAdapter().problems({"voice_probability": 0.7}) == []


@pytest.mark.parametrize("key", ["url", "hash", "voice_probability"])
def test_the_schema_describes_every_setting(key: str) -> None:
    assert key in cast("dict[str, object]", SileroVoiceDetectorAdapter().schema["properties"])


def test_every_problem_of_a_section_is_told_with_its_key() -> None:
    problems = SileroVoiceDetectorAdapter().problems({"voice_probability": "high", "volume": 1})
    assert sorted((problem.detail, problem.category) for problem in problems) == [
        ("voice_probability", Category.COULD_NOT_START),
        ("volume", Category.COULD_NOT_START),
    ]


def test_it_is_available_everywhere() -> None:
    assert SileroVoiceDetectorAdapter().available()


async def test_the_detector_it_opens_holds_the_threshold_of_its_section() -> None:
    async with SileroVoiceDetectorAdapter().opened({"voice_probability": 0.7}, context("voice_activity")) as detector:
        assert detector.threshold == 0.7
