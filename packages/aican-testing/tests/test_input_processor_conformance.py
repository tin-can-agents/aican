from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from aican_input_processor.ports import DelayEstimator, Estimate, InputProcessor
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.input_processor_conformance import InputProcessorConformance, inconsistent, unfilled

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

SCHEMA: Schema = {"properties": {}}


@dataclass(frozen=True, slots=True)
class Estimating:
    delay: float = 0.1

    def __call__(self, _heard: bytes, _played: bytes, /) -> Estimate | None:
        return Estimate(delay=self.delay, strength=1.0)


@dataclass(frozen=True, slots=True, kw_only=True)
class Passing:
    lead: float = 0.1
    estimator: DelayEstimator | None = None
    cut: int = 0

    def __call__(self, heard: bytes, _reference: bytes, /) -> bytes:
        return heard[self.cut :]


class ScriptedAdapter:
    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[InputProcessor]:
        yield Passing(estimator=Estimating())


class TestAnInputProcessorConforms(InputProcessorConformance):
    @pytest.fixture
    def input_processor_adapter(self) -> ScriptedAdapter:
        return ScriptedAdapter()

    @pytest.fixture
    def input_processor_section(self) -> Section:
        return {}


def test_a_processor_that_keeps_the_length_and_estimates_nothing_is_right() -> None:
    assert inconsistent(Passing()) == []


def test_a_negative_lead_is_wrong() -> None:
    assert inconsistent(Passing(lead=-0.1)) == ["lead is a negative duration"]


def test_a_processed_sound_of_another_length_is_wrong() -> None:
    assert inconsistent(Passing(cut=2)) == ["what is processed is not as long as what was heard"]


def test_a_negative_estimate_is_wrong() -> None:
    assert inconsistent(Passing(estimator=Estimating(-1.0))) == ["the delay estimated is negative"]


def test_an_adapter_that_fills_the_port_is_right() -> None:
    assert unfilled(ScriptedAdapter()) == []


def test_an_object_that_does_not_fill_the_port_is_wrong() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]
