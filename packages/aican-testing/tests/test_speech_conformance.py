from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from enum import Enum
from typing import override

import anyio
import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.events import Event, Failed, Ready, Reloaded
from aican_kernel.problems import Category, Problem
from aican_speech.ports import Cache, Shaping, Synthesis, SynthesisFailed
from aican_testing.speech_conformance import (
    Outage,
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
    unrecovered,
    verdict,
)

pytestmark = pytest.mark.anyio

SCHEMA: Schema = {"properties": {"url": {"description": "The server."}}}
UNDESCRIBED: Schema = {"properties": {"url": {"description": "The server."}, "model": {}}}

TROUBLE = Problem(category=Category.RECOVERING, message="not yet", detail="/health")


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

    def shaped(self, _shaping: Shaping, /) -> Synthesis:
        return self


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
        await context.publish(Ready(brick=context.brick))
        yield Scripted()


class Flaw(Enum):
    NEVER_READY = "never ready"
    NEVER_FAILED = "never failed"
    NEVER_BACK = "never back"


class LosingAdapter(ScriptedAdapter):
    def __init__(self, flaw: Flaw | None = None) -> None:
        super().__init__()
        self._flaw: Flaw | None = flaw
        self._back: anyio.Event = anyio.Event()

    def ends(self) -> None:
        self._back.set()

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, context: Context, /) -> AsyncGenerator[Synthesis]:
        async def told(event: Event, silenced: Flaw) -> None:
            if self._flaw is not silenced:
                await context.publish(event)

        async def followed() -> None:
            await self._back.wait()
            await told(Ready(brick=context.brick), Flaw.NEVER_BACK)

        async def lost() -> None:
            await told(Failed(brick=context.brick, problem=TROUBLE), Flaw.NEVER_FAILED)

        await told(Ready(brick=context.brick), Flaw.NEVER_READY)
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(followed)
            yield Losing(lost)
            tasks.cancel_scope.cancel()


class Losing(Scripted):
    def __init__(self, lost: Callable[[], Awaitable[None]]) -> None:
        self._lost: Callable[[], Awaitable[None]] = lost

    @override
    async def whole(self, sentence: str, /) -> bytes | SynthesisFailed:
        await self._lost()
        return SynthesisFailed(sentence=sentence, reason="down")


def nothing() -> None:
    return None


def outage_of(adapter: LosingAdapter) -> Outage:
    return Outage(adapter=adapter, section={}, begins=nothing, ends=adapter.ends)


class TestASpeechConforms(SpeechConformance):
    @pytest.fixture
    def speech_adapter(self) -> ScriptedAdapter:
        return ScriptedAdapter()

    @pytest.fixture
    def speech_section(self) -> Section:
        return {}

    @pytest.fixture
    def outage(self) -> Outage:
        return outage_of(LosingAdapter())


@pytest.mark.parametrize(
    ("flaw", "wrongs"),
    [
        (None, []),
        (Flaw.NEVER_READY, ["the adapter did not say that it is ready with a server that answers"]),
        (Flaw.NEVER_FAILED, ["the adapter did not say that it failed once its server was down"]),
        (
            Flaw.NEVER_BACK,
            ["the adapter did not say by itself that it is ready again once its server was back"],
        ),
    ],
)
async def test_an_adapter_that_does_not_follow_the_outage_of_its_server_is_found(
    flaw: Flaw | None, wrongs: list[str]
) -> None:
    assert await unrecovered(outage_of(LosingAdapter(flaw)), 0.05) == wrongs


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


async def test_the_events_told_are_kept() -> None:
    told = Told()
    await told(Ready(brick="speech"))
    assert told.events == [Ready(brick="speech")]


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
    assert await unfounded(Mute(), [Failed(brick="speech", problem=TROUBLE)]) == []


async def test_a_voice_that_says_nothing_of_itself_is_found() -> None:
    assert await verdict(Verdict(), 0.0) == ["the adapter said neither that it is ready nor that it failed"]


async def test_an_event_that_is_no_verdict_gives_none() -> None:
    told = Verdict()
    await told(Reloaded(changed=frozenset({"speech_synthesis"})))
    assert not told.given.is_set()
