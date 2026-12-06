from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Final

import pytest
from aican_acknowledgement.ports import Voice
from aican_speech.ports import Cache, SynthesisFailed

from aican.entrypoints.voices import Voices

pytestmark = pytest.mark.anyio

SOUND: Final = b"\x01\x00"


@dataclass(frozen=True, slots=True)
class Engine:
    fingerprint: str

    @property
    def attributes(self) -> Mapping[str, str]:
        return {}

    async def whole(self, _sentence: str, /) -> bytes | SynthesisFailed:
        return SOUND

    async def stream(self, _sentence: str, _hear: Callable[[bytes], Awaitable[None]], /) -> SynthesisFailed | None:
        return None

    def cache(self, _name: str, /) -> Cache:
        raise NotImplementedError


@dataclass(slots=True)
class Follower:
    prepared: list[tuple[str, str]] = field(default_factory=list)

    async def __call__(self, voice: Voice, /, *, live: str) -> None:
        self.prepared.append((voice.fingerprint, live))


def ready(engine: Engine) -> Voices:
    voices = Voices(engine)
    voices.ready = True
    return voices


async def test_a_sentence_is_voiced_by_the_live_voice() -> None:
    assert await Voices(Engine("first")).whole("Hello.") == SOUND


async def test_a_follower_joining_before_the_voice_is_ready_prepares_nothing() -> None:
    follower = Follower()
    async with Voices(Engine("first")).following(follower):
        assert follower.prepared == []


async def test_a_follower_joining_a_ready_voice_prepares_it_at_once() -> None:
    follower = Follower()
    async with ready(Engine("first")).following(follower):
        assert follower.prepared == [("first", "first")]


async def test_a_follower_joining_while_a_voice_is_coming_prepares_both() -> None:
    voices = ready(Engine("first"))
    voices.target = Engine("second")
    follower = Follower()
    async with voices.following(follower):
        assert follower.prepared == [("first", "first"), ("second", "first")]


async def test_every_follower_prepares_a_coming_voice() -> None:
    voices = Voices(Engine("first"))
    one, other = Follower(), Follower()
    async with voices.following(one), voices.following(other):
        await voices.prepare(Engine("second"))
    assert (one.prepared, other.prepared) == ([("second", "first")], [("second", "first")])


async def test_a_follower_gone_prepares_no_more() -> None:
    voices = Voices(Engine("first"))
    follower = Follower()
    async with voices.following(follower):
        pass
    await voices.prepare(Engine("second"))
    assert follower.prepared == []


async def test_a_voice_said_ready_again_is_prepared_again() -> None:
    voices = ready(Engine("first"))
    follower = Follower()
    async with voices.following(follower):
        await voices.refresh()
    assert follower.prepared == [("first", "first"), ("first", "first")]


async def test_nothing_is_prepared_when_a_voice_is_said_ready_before_the_greeting() -> None:
    voices = Voices(Engine("first"))
    follower = Follower()
    async with voices.following(follower):
        await voices.refresh()
    assert follower.prepared == []
