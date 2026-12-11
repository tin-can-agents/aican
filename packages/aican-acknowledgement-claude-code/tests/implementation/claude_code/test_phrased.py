from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import anyio
import pytest
from aican_acknowledgement.ports import Clip, Outcome, Refused, Request
from aican_acknowledgement_claude_code.implementation.claude_code.phrased import Phrased

pytestmark = pytest.mark.anyio

SOUND = b"\x01\x00" * 480
ROUTED_WORDS = "Stop now."
PATIENT = 5.0


@dataclass(slots=True)
class Writer:
    phrases: dict[str, str | None]
    asked: list[str] = field(default_factory=list)
    release: anyio.Event = field(default_factory=anyio.Event)
    held: frozenset[str] = frozenset()

    async def __call__(self, words: str, /) -> str | None:
        self.asked.append(words)
        if words in self.held:
            await self.release.wait()
        return self.phrases.get(words, "Go on.")


@dataclass(slots=True)
class Fallback:
    last: list[str] = field(default_factory=list)

    def anticipate(self, _request: Request, /) -> None:
        pass

    def said(self, sentence: str, /) -> None:
        self.last.append(sentence)

    async def __call__(self, _request: Request, /) -> Clip | None:
        return ("Let me see.", SOUND)


async def voiced(sentence: str) -> bytes | None:
    return None if sentence.startswith("Silent") else SOUND


def review(text: str, /, *, last: str | None) -> str | Refused:
    if text.startswith("I will"):
        return Refused(reason="forbidden", phrase=text, matched="I will")
    return Refused(reason="repeated", phrase=text, matched=None) if text == last else text


def asked(words: str) -> Request:
    return Request(words=words, route="stop" if words == ROUTED_WORDS else None, fallback="neutral", voice="first")


@dataclass(slots=True)
class Phrasing:
    phrased: Phrased
    told: list[Outcome]
    fallback: Fallback


@asynccontextmanager
async def phrasing(
    writer: Writer, *, wait: float = PATIENT, fallback: Fallback | None = None
) -> AsyncGenerator[Phrasing]:
    behind = Fallback() if fallback is None else fallback
    told: list[Outcome] = []
    async with anyio.create_task_group() as tasks:
        phrased = Phrased(
            phrase=writer,
            voice=voiced,
            review=review,
            routed=frozenset({"stop"}),
            wait=wait,
            clock=anyio.current_time,
            tasks=tasks,
            tell=told.append,
            fallback=behind,
        )
        yield Phrasing(phrased, told, behind)
        writer.release.set()


async def test_a_written_phrase_is_played_with_its_voice() -> None:
    async with phrasing(Writer({"Where are we?": "Let me think."})) as each:
        assert await each.phrased(asked("Where are we?")) == ("Let me think.", SOUND)


async def test_a_written_phrase_is_told_with_its_source_and_delays() -> None:
    async with phrasing(Writer({"Where are we?": "Let me think."})) as each:
        _ = await each.phrased(asked("Where are we?"))
    told = each.told[0]
    assert (told.source, told.sentence, told.reason) == ("phrased", "Let me think.", None)
    assert told.phrasing is not None
    assert told.voicing is not None


async def test_words_anticipated_are_written_once() -> None:
    writer = Writer({})
    async with phrasing(writer) as each:
        each.phrased.anticipate(asked("Where are we?"))
        each.phrased.anticipate(asked("Where are we?"))
        _ = await each.phrased(asked("Where are we?"))
    assert writer.asked == ["Where are we?"]


async def test_words_anticipated_but_never_acknowledged_are_forgotten() -> None:
    writer = Writer({})
    async with phrasing(writer) as each:
        each.phrased.anticipate(asked("Where"))
        _ = await each.phrased(asked("Where are we?"))
        _ = await each.phrased(asked("Where"))
    assert writer.asked == ["Where", "Where are we?", "Where"]


async def test_a_phrase_too_late_gives_way_to_the_fallback_and_is_told_as_late() -> None:
    writer = Writer({}, held=frozenset({"Where are we?"}))
    async with phrasing(writer, wait=0.01) as each:
        assert await each.phrased(asked("Where are we?")) == ("Let me see.", SOUND)
    assert (each.told[0].source, each.told[0].sentence, each.told[0].reason) == ("routed", "Let me see.", "late")


@pytest.mark.parametrize(
    ("phrase", "reason"),
    [("I will check where we are.", "forbidden"), (None, "no phrase"), ("Silent, sure.", "unvoiced")],
)
async def test_a_phrase_that_cannot_be_said_gives_way_to_the_fallback_and_tells_why(
    phrase: str | None, reason: str
) -> None:
    async with phrasing(Writer({"Where are we?": phrase})) as each:
        assert await each.phrased(asked("Where are we?")) == ("Let me see.", SOUND)
    assert each.told[0].reason == reason


async def test_words_of_a_routed_route_are_never_written() -> None:
    writer = Writer({})
    async with phrasing(writer) as each:
        each.phrased.anticipate(asked(ROUTED_WORDS))
        _ = await each.phrased(asked(ROUTED_WORDS))
    assert (writer.asked, each.told[0].reason) == ([], "kept by the router")


async def test_a_closed_phrasing_leaves_every_acknowledgement_to_the_fallback() -> None:
    writer = Writer({})
    async with phrasing(writer) as each:
        each.phrased.closed = True
        each.phrased.anticipate(asked("Where are we?"))
        assert await each.phrased(asked("Where are we?")) == ("Let me see.", SOUND)
    assert (writer.asked, each.told[0].reason) == ([], "closed")


async def test_the_fallback_is_told_of_a_phrase_just_played_so_as_not_to_repeat_it() -> None:
    async with phrasing(Writer({})) as each:
        _ = await each.phrased(asked("Where are we?"))
    assert each.fallback.last == ["Go on."]


async def test_the_same_phrase_is_not_played_twice_in_a_row() -> None:
    async with phrasing(Writer({})) as each:
        _ = await each.phrased(asked("Where are we?"))
        _ = await each.phrased(asked("And now?"))
    assert each.told[1].reason == "repeated"


async def test_without_a_fallback_a_late_phrase_leaves_silence() -> None:
    writer = Writer({}, held=frozenset({"Where are we?"}))
    async with phrasing(writer, wait=0.01) as each:
        each.phrased.fallback = None
        each.phrased.said("Hello.")
        assert await each.phrased(asked("Where are we?")) is None
