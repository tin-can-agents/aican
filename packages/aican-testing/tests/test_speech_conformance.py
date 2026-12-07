from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from typing import override

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.events import Event, Ready, Starting, Stopped
from aican_kernel.problems import Category, Problem
from aican_speech.ports import Cache, Synthesis, SynthesisFailed
from aican_testing.speech_conformance import (
    SpeechConformance,
    Told,
    Verdict,
    not_text,
    nothing_wrong,
    problems,
    shapeless,
    undescribed,
    unfounded,
    unnamed,
    untold,
    verdict,
)

pytestmark = pytest.mark.anyio

SCHEMA: Schema = {"properties": {"url": {"description": "The server."}}}
UNDESCRIBED: Schema = {"properties": {"url": {"description": "The server."}, "model": {}}}


class Kept:
    async def __call__(self, sentence: str, /) -> bytes | None:
        return sentence.encode()

    async def stored(self, sentence: str, /) -> bytes | None:
        return sentence.encode()

    async def prune(self) -> None:
        return None


class Scripted:
    @property
    def fingerprint(self) -> str:
        return "scripted"

    @property
    def attributes(self) -> Mapping[str, str]:
        return {"aican.speech.model": "scripted"}

    async def whole(self, sentence: str, /) -> bytes | SynthesisFailed:
        return sentence.encode()

    async def stream(self, sentence: str, hear: Callable[[bytes], Awaitable[None]], /) -> SynthesisFailed | None:
        await hear(sentence.encode())

    def cache(self, _name: str, /) -> Cache:
        return Kept()


class ScriptedAdapter:
    def __init__(self, schema: Schema = SCHEMA, troubles: tuple[Problem, ...] = ()) -> None:
        self._schema: Schema = schema
        self._troubles: tuple[Problem, ...] = troubles

    @property
    def schema(self) -> Schema:
        return self._schema

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return list(self._troubles)

    @asynccontextmanager
    async def opened(self, _section: Section, context: Context, /) -> AsyncGenerator[Synthesis]:
        await context.publish(Starting(brick=context.brick))
        await context.publish(Ready(brick=context.brick))
        try:
            yield Scripted()
        finally:
            await context.publish(Stopped(brick=context.brick))


class TestASpeechConforms(SpeechConformance):
    @pytest.fixture
    def speech_adapter(self) -> ScriptedAdapter:
        return ScriptedAdapter()

    @pytest.fixture
    def speech_section(self) -> Section:
        return {}


def test_a_check_with_nothing_wrong_passes() -> None:
    nothing_wrong([])


def test_a_check_that_finds_something_wrong_fails_and_says_what() -> None:
    with pytest.raises(AssertionError, match="no description"):
        nothing_wrong(["no description"])


def test_a_setting_without_a_description_is_found() -> None:
    assert undescribed(ScriptedAdapter(UNDESCRIBED)) == ["the setting model has no description"]


def test_a_problem_of_the_section_is_told_with_its_category_and_its_key() -> None:
    trouble = Problem(category=Category.COULD_NOT_START, message="must be positive", detail="timeout")
    assert problems(ScriptedAdapter(troubles=(trouble,)), {}) == ["could not start: must be positive (timeout)"]


def test_an_adapter_that_says_nothing_is_found() -> None:
    assert untold([]) == [
        "the adapter did not say it was starting first",
        "the adapter did not say it stopped last",
    ]


def test_an_adapter_that_starts_and_stops_is_not_found_wanting() -> None:
    events: list[Event] = [Starting(brick="speech"), Stopped(brick="speech")]
    assert untold(events) == []


async def test_the_events_told_are_kept() -> None:
    told = Told()
    await told(Starting(brick="speech"))
    assert told.events == [Starting(brick="speech")]


def test_a_voice_and_a_cache_of_the_shape_of_the_port_are_not_found_wanting() -> None:
    assert shapeless(Scripted(), Kept()) == []


def test_a_voice_and_a_cache_that_are_not_what_the_port_says_are_found() -> None:
    assert shapeless(object(), object()) == ["the voice is not a Synthesis", "the cache is not a Cache"]


def test_a_fingerprint_that_is_empty_or_changes_is_found() -> None:
    assert (unnamed("a", "a"), unnamed("", "")) == ([], ["the fingerprint is empty"])
    assert unnamed("a", "b") == ["the fingerprint changed between two readings"]


def test_an_attribute_that_is_not_text_is_found() -> None:
    assert not_text({"aican.speech.speed": 1.2, "aican.speech.model": "x"}) == [
        "the attribute aican.speech.speed is not text"
    ]


class Mute(Scripted):
    @override
    async def whole(self, sentence: str, /) -> bytes | SynthesisFailed:
        return SynthesisFailed(sentence=sentence, reason="no model")


async def test_a_voice_that_says_it_is_ready_and_cannot_speak_is_found() -> None:
    assert await unfounded(Mute(), [Ready(brick="speech")]) == [
        "the adapter said it was ready and cannot speak: no model"
    ]


async def test_a_voice_that_cannot_speak_and_does_not_say_it_is_ready_is_not_found_wanting() -> None:
    assert await unfounded(Mute(), [Starting(brick="speech")]) == []


async def test_a_voice_that_says_nothing_of_itself_is_found() -> None:
    assert await verdict(Verdict(), 0.0) == ["the adapter said neither that it is ready nor that it failed"]
