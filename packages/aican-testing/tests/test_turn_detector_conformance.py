from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.turn_detector_conformance import TurnDetectorConformance, inconsistent, unfilled
from aican_turn_detector.ports import TurnDetector

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping

SCHEMA: Schema = {"properties": {"turn_threshold": {"description": "The probability."}}}


@dataclass(frozen=True, slots=True, kw_only=True)
class Judging:
    short_pause: float | None = 0.2
    unfinished_silence: float | None = 2.0
    threshold: float | None = 0.5

    @property
    def attributes(self) -> Mapping[str, str | float | bool]:
        return {}

    def probability(self, pcm: bytes, rate: int, /) -> float:
        return min(1.0, len(pcm) / rate)


class ScriptedAdapter:
    def __init__(self, detector: TurnDetector) -> None:
        self._detector: TurnDetector = detector

    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[TurnDetector]:
        yield self._detector


class TestATurnDetectorConforms(TurnDetectorConformance):
    @pytest.fixture
    def turn_detector_adapter(self) -> ScriptedAdapter:
        return ScriptedAdapter(Judging())

    @pytest.fixture
    def turn_detector_section(self) -> Section:
        return {}


class TestADetectorThatNeverJudgesConforms(TurnDetectorConformance):
    @pytest.fixture
    def turn_detector_adapter(self) -> ScriptedAdapter:
        return ScriptedAdapter(Judging(short_pause=None, unfinished_silence=None, threshold=None))

    @pytest.fixture
    def turn_detector_section(self) -> Section:
        return {}


def test_a_detector_that_judges_with_sensible_pauses_and_threshold_is_right() -> None:
    assert inconsistent(Judging()) == []


def test_a_detector_that_never_judges_is_right() -> None:
    assert inconsistent(Judging(short_pause=None, unfinished_silence=None, threshold=None)) == []


def test_a_detector_that_gives_only_some_of_the_three_is_wrong() -> None:
    assert inconsistent(Judging(threshold=None)) == [
        "short_pause, unfinished_silence and threshold are all given or none of them is"
    ]


def test_a_pause_that_is_not_positive_is_wrong() -> None:
    assert inconsistent(Judging(short_pause=0.0)) == ["short_pause is not a positive duration"]


def test_an_unfinished_silence_that_does_not_outlast_the_short_pause_is_wrong() -> None:
    assert inconsistent(Judging(short_pause=0.5, unfinished_silence=0.5)) == [
        "unfinished_silence does not outlast short_pause"
    ]


def test_a_threshold_outside_zero_and_one_is_wrong() -> None:
    assert inconsistent(Judging(threshold=1.5)) == ["1.5 is not a probability"]


def test_an_adapter_that_fills_the_port_is_right() -> None:
    assert unfilled(ScriptedAdapter(Judging())) == []


def test_an_object_that_does_not_fill_the_port_is_wrong() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]
