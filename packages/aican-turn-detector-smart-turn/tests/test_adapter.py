from typing import cast

import pytest
from aican_kernel.adapter import Section
from aican_kernel.problems import Category
from aican_testing.conformance import context
from aican_testing.turn_detector_conformance import TurnDetectorConformance
from aican_turn_detector_smart_turn.adapter import SmartTurnDetectorAdapter

pytestmark = pytest.mark.anyio


class TestSmartTurnConforms(TurnDetectorConformance):
    @pytest.fixture
    def turn_detector_adapter(self) -> SmartTurnDetectorAdapter:
        return SmartTurnDetectorAdapter()

    @pytest.fixture
    def turn_detector_section(self) -> Section:
        return {"turn_threshold": 0.6}


def test_the_schema_describes_every_setting() -> None:
    assert sorted(cast("dict[str, object]", SmartTurnDetectorAdapter().schema["properties"])) == [
        "file",
        "model",
        "revision",
        "short_pause",
        "turn_threshold",
        "unfinished_silence",
    ]


def test_every_problem_of_a_section_is_told_with_its_key() -> None:
    problems = SmartTurnDetectorAdapter().problems({"turn_threshold": "high", "volume": 1})
    assert sorted((problem.detail, problem.category) for problem in problems) == [
        ("turn_threshold", Category.COULD_NOT_START),
        ("volume", Category.COULD_NOT_START),
    ]


def test_a_section_with_no_problem_gives_none() -> None:
    assert SmartTurnDetectorAdapter().problems({}) == []


def test_it_is_available_everywhere() -> None:
    assert SmartTurnDetectorAdapter().available()


async def test_the_detector_it_opens_holds_the_pauses_and_the_threshold_of_its_section() -> None:
    section = {"short_pause": 0.3, "unfinished_silence": 2.5, "turn_threshold": 0.7}
    async with SmartTurnDetectorAdapter().opened(section, context("end_of_turn")) as detector:
        assert (detector.short_pause, detector.unfinished_silence, detector.threshold) == (0.3, 2.5, 0.7)
        assert detector.attributes == {"aican.hearing.smart_turn": True, "aican.hearing.turn_threshold": 0.7}
