from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, cast

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.transcriber_conformance import TranscriberConformance, malformed, unfilled
from aican_transcriber.ports import Transcriber
from aican_transcriber.transcript import Transcript

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping

SCHEMA: Schema = {"properties": {"model": {"description": "The model."}}}


class Saying:
    @property
    def attributes(self) -> Mapping[str, str]:
        return {}

    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return Transcript(text="hello", scores=f"{len(pcm)} bytes at {rate} Hz in {language}", confidence=-0.2)


class ScriptedAdapter:
    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[Transcriber]:
        yield Saying()


class TestATranscriberConforms(TranscriberConformance):
    @pytest.fixture
    def transcriber_adapter(self) -> ScriptedAdapter:
        return ScriptedAdapter()

    @pytest.fixture
    def transcriber_section(self) -> Section:
        return {}


def test_a_transcript_of_texts_and_a_confidence_is_right() -> None:
    assert malformed(Transcript(text="hello", scores="0.9", confidence=-0.2)) == []


def test_a_transcript_without_a_confidence_is_right() -> None:
    assert malformed(Transcript(text="hello", scores="0.9", confidence=None)) == []


def test_a_transcript_that_is_not_made_of_texts_is_wrong() -> None:
    broken = Transcript(text=cast("str", cast("object", 1)), scores=cast("str", cast("object", None)), confidence=None)
    assert malformed(broken) == [
        "the text of the transcript is not a text",
        "the scores of the transcript is not a text",
    ]


def test_a_confidence_that_is_not_a_number_is_wrong() -> None:
    broken = Transcript(text="hello", scores="0.9", confidence=cast("float", cast("object", "sure")))
    assert malformed(broken) == ["the confidence of the transcript is neither a number nor nothing"]


def test_an_adapter_that_fills_the_port_is_right() -> None:
    assert unfilled(ScriptedAdapter()) == []


def test_an_object_that_does_not_fill_the_port_is_wrong() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]
