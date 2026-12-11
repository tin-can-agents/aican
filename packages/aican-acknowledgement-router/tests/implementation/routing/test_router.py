from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest
from aican_acknowledgement.ports import Request
from aican_acknowledgement_router.implementation.routing.router import Router

pytestmark = pytest.mark.anyio

SOUND = b"\x01\x00" * 480
SENTENCES = {
    "question": ("Let me see.", "Good question."),
    "neutral": ("Alright.", "Silent."),
    "neutral_question": ("Let me see.", "Fine."),
    "mute": ("Silent.",),
}


def first(pool: Sequence[str]) -> str:
    return pool[0]


@dataclass(slots=True)
class Cache:
    pruned: list[str]
    name: str

    async def __call__(self, sentence: str, /) -> bytes | None:
        return None if sentence.startswith("Silent") else SOUND

    async def prune(self) -> None:
        self.pruned.append(self.name)


@dataclass(slots=True)
class Voice:
    fingerprint: str = "first"
    pruned: list[str] = field(default_factory=list)

    def cache(self, name: str, /) -> Cache:
        return Cache(self.pruned, name)


def asked(route: str | None, fallback: str = "neutral", voice: str = "first") -> Request:
    return Request(words="Where are we?", route=route, fallback=fallback, voice=voice)


async def recorded() -> Router:
    router = Router(draw=first, sentences=SENTENCES)
    await router.prepare(Voice(), live="first")
    return router


async def test_no_clip_is_chosen_before_they_are_recorded() -> None:
    assert await Router(draw=first, sentences=SENTENCES)(asked("question")) is None


async def test_the_route_of_the_words_chooses_the_pool() -> None:
    assert await (await recorded())(asked("question")) == ("Let me see.", SOUND)


async def test_words_of_no_route_get_the_pool_they_fall_back_on() -> None:
    assert await (await recorded())(asked(None)) == ("Alright.", SOUND)


async def test_a_route_without_any_voiced_clip_plays_nothing() -> None:
    assert await (await recorded())(asked("mute")) is None


async def test_the_same_clip_is_not_played_twice_in_a_row_from_two_pools() -> None:
    router = await recorded()
    _ = await router(asked("question"))
    assert await router(asked(None, "neutral_question")) == ("Fine.", SOUND)


async def test_a_sentence_said_elsewhere_is_not_repeated() -> None:
    router = await recorded()
    router.anticipate(asked("question"))
    router.said("Let me see.")
    assert await router(asked("question")) == ("Good question.", SOUND)


async def test_a_sentence_without_voice_is_left_out() -> None:
    assert (await recorded()).voices["first"]["neutral"] == {"Alright.": SOUND}


async def test_the_clips_of_the_live_voice_are_kept_while_another_is_voiced() -> None:
    router = await recorded()
    await router.prepare(Voice("second"), live="first")
    await router.prepare(Voice("third"), live="first")
    assert sorted(router.voices) == ["first", "third"]


async def test_a_request_is_answered_in_the_voice_it_names() -> None:
    assert await (await recorded())(asked("question", voice="second")) is None


async def test_the_clips_voiced_prune_their_cache() -> None:
    voice = Voice()
    await Router(draw=first, sentences=SENTENCES).prepare(voice, live="first")
    assert voice.pruned == ["acknowledgements"]
