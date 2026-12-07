from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager

import pytest
from aican_encoder.ports import Encoder, Scores
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.encoder_conformance import EncoderConformance, misscored, unfilled


class Words:
    def scorer(self, examples: Sequence[Sequence[str]], /) -> Scores:
        return lambda text: [float(text in route) for route in examples]


class WordsAdapter:
    @property
    def schema(self) -> Schema:
        return {"properties": {}}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[Encoder]:
        yield Words()


class TestAnEncoderConforms(EncoderConformance):
    @pytest.fixture
    def encoder_adapter(self) -> WordsAdapter:
        return WordsAdapter()

    @pytest.fixture
    def encoder_section(self) -> Section:
        return {}


def test_an_object_that_is_no_adapter_is_found() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]


def test_a_missing_score_is_found() -> None:
    assert misscored([1.0]) == ["there is not one score per route"]


def test_an_example_scoring_higher_elsewhere_is_found() -> None:
    assert misscored([0.0, 1.0]) == ["an example of a route does not score highest on its own route"]
