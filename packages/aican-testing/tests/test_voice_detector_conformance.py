from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.voice_detector_conformance import VoiceDetectorConformance, out_of_range, unfilled
from aican_voice_detector.ports import VoiceDetector

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

SCHEMA: Schema = {"properties": {"voice_probability": {"description": "The probability."}}}


@dataclass(slots=True)
class Counting:
    threshold: float = 0.5
    heard: int = field(default=0)

    def probability(self, pcm: bytes, rate: int, /) -> float:
        self.heard += 1
        return min(1.0, len(pcm) / rate)


class ScriptedAdapter:
    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[VoiceDetector]:
        yield Counting()


class TestAVoiceDetectorConforms(VoiceDetectorConformance):
    @pytest.fixture
    def voice_detector_adapter(self) -> ScriptedAdapter:
        return ScriptedAdapter()

    @pytest.fixture
    def voice_detector_section(self) -> Section:
        return {}


def test_a_threshold_outside_zero_and_one_is_wrong() -> None:
    assert out_of_range(Counting(threshold=1.5)) == ["1.5 is not a probability"]


def test_a_threshold_between_zero_and_one_is_right() -> None:
    assert out_of_range(Counting(threshold=0.3)) == []


def test_an_adapter_that_fills_the_port_is_right() -> None:
    assert unfilled(ScriptedAdapter()) == []


def test_an_object_that_does_not_fill_the_port_is_wrong() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]
