from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import override

import pytest
from aican_grammar.ports import Grammar, GrammarAdapter, Recognizer
from aican_grammar.vocabulary import Intent, Vocabulary
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.grammar_conformance import (
    EXPECTED,
    OF_NO_DOMAIN,
    ON_A_CHANNEL,
    SPELLED_OUT,
    GrammarConformance,
    missing,
    unfilled,
    unlike,
)


class ThreeSentences:
    @property
    def sentences(self) -> tuple[str, ...]:
        return SPELLED_OUT

    def __call__(self, text: str, /) -> Intent | None:
        return {"stop Player": EXPECTED, "stop the alarm": ON_A_CHANNEL, "speak louder": OF_NO_DOMAIN}.get(text)


class Fixed:
    def built(self, _vocabulary: Vocabulary, /) -> Recognizer:
        return ThreeSentences()


class FakeAdapter(GrammarAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return {"properties": {}}

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[Grammar]:
        yield Fixed()


class TestFakeConforms(GrammarConformance):
    @pytest.fixture
    def grammar_adapter(self) -> FakeAdapter:
        return FakeAdapter()

    @pytest.fixture
    def grammar_section(self) -> Section:
        return {}


def test_an_adapter_of_no_port_does_not_fill_it() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]


def test_what_is_not_expected_is_told() -> None:
    assert unlike(None, EXPECTED) == [f"None was heard, not {EXPECTED}"]


def test_a_sentence_left_out_is_told() -> None:
    assert missing(SPELLED_OUT[1:]) == ["stop Player is not among the sentences"]
