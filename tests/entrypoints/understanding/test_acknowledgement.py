from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from aican_acknowledgement.ports import Acknowledgement, Clip, Outcome, Prepare, Refused, Request
from aican_kernel.adapter import Context
from aican_kernel.bus import Bus

from aican.configuration.language import LanguagePack, PhrasingWording, language_pack
from aican.configuration.settings import AcknowledgementSettings
from aican.entrypoints.lifecycle import Draining, switched
from aican.entrypoints.understanding.acknowledgement import (
    Acknowledged,
    Opening,
    adapter_of,
    bridge_of,
    chosen,
    request_of,
    review_of,
    section_of,
)
from aican.features.conversation.domain.turn_trace import AcknowledgementChosen, Report

pytestmark = pytest.mark.anyio

SOUND: Final = b"\x01\x00" * 480
WORDING: Final = PhrasingWording(prompt="Acknowledge.", warm_up="Hello.", forbidden=(r"\bI will\b",))
ENGLISH: Final = language_pack("en")

DRAINING = Draining(port="acknowledgement", after=60.0)


class Cache:
    async def __call__(self, _sentence: str, /) -> bytes | None:
        return SOUND

    async def prune(self) -> None:
        pass


class Voice:
    @property
    def fingerprint(self) -> str:
        return "first"

    def cache(self, _name: str, /) -> Cache:
        return Cache()


class Voices:
    @asynccontextmanager
    async def following(self, prepare: Prepare, /) -> AsyncGenerator[None]:
        await prepare(Voice(), live="first")
        yield

    async def whole(self, _sentence: str, /) -> bytes | None:
        return SOUND


def no_route(_words: str) -> str | None:
    return None


def language(wording: PhrasingWording | None) -> LanguagePack:
    return ENGLISH.model_copy(update={"phrasing": wording})


def settings(**values: object) -> AcknowledgementSettings:
    return AcknowledgementSettings.model_validate(values)


@dataclass(slots=True)
class Told:
    reports: list[Report] = field(default_factory=list)

    def opening(self, chosen_settings: AcknowledgementSettings, wording: PhrasingWording | None = None) -> Opening:
        return Opening(
            settings=chosen_settings,
            language=language(wording),
            bridge=bridge_of(Voices(), language(wording), self.reports.append),
            context=Context(
                brick="acknowledgement", clock=anyio.current_time, publish=Bus(buffer=1).publish, section=dict
            ),
        )


def neutral(clip: Clip | None) -> bool:
    return clip is not None and clip[0] in ENGLISH.neutral_acknowledgements


async def said(opening: Opening) -> Clip | None:
    async with switched(opening.opened(), DRAINING) as switch:
        return await Acknowledged(switch=switch, route_of=no_route, voice="first")("The repository is clean.")


@dataclass(slots=True)
class Hanging:
    reached: anyio.Event = field(default_factory=anyio.Event)

    def anticipate(self, _request: Request, /) -> None: ...

    def said(self, _sentence: str, /) -> None: ...

    async def __call__(self, request: Request, /) -> Clip | None:
        self.reached.set()
        await anyio.sleep_forever()
        return (request.words, SOUND)


async def said_while_replaced() -> list[Clip | None]:
    clips: list[Clip | None] = []
    hurried = Draining(port="acknowledgement", after=0.01)
    hanging = Hanging()
    async with switched(nullcontext[Acknowledgement](hanging), hurried) as switch, anyio.create_task_group() as tasks:

        async def acknowledged() -> None:
            clips.append(await Acknowledged(switch=switch, route_of=no_route, voice="first")("Done."))

        _ = tasks.start_soon(acknowledged)
        await hanging.reached.wait()
        await switch.switch(nullcontext[Acknowledgement](Hanging()))
    return clips


async def test_an_acknowledgement_cut_by_a_reload_past_the_delay_says_nothing() -> None:
    assert await said_while_replaced() == [None]


def test_an_unknown_acknowledgement_is_refused() -> None:
    with pytest.raises(LookupError, match="ollama"):
        _ = adapter_of("ollama")


def test_an_adapter_is_handed_its_table_and_the_sentences_of_the_language() -> None:
    section = section_of(
        settings(adapter="claude_code", claude_code={"model": "sonnet"}), language(WORDING), "claude_code"
    )
    sentences = cast("dict[str, list[str]]", section["sentences"])
    assert (section["model"], section["prompt"], section["warm_up"]) == ("sonnet", "Acknowledge.", "Hello.")
    assert sentences["neutral_question"] == list(ENGLISH.neutral_question_acknowledgements)


def test_a_language_without_wording_hands_no_prompt_nor_review() -> None:
    assert "prompt" not in section_of(settings(), language(None), "router")
    assert review_of(None) is None


def test_the_rules_of_the_domain_review_a_written_phrase() -> None:
    review = review_of(WORDING)
    assert review is not None
    assert review("Go on.", last=None) == "Go on."
    assert review("I will see.", last=None) == Refused(reason="forbidden", phrase="I will see.", matched="I will")


def test_a_request_carries_the_route_the_fallback_and_the_voice() -> None:
    assert request_of("Where are we?", no_route, "first") == Request(
        words="Where are we?", route=None, fallback="neutral_question", voice="first"
    )


def test_an_outcome_is_reported_as_the_acknowledgement_chosen_at_its_time() -> None:
    outcome = Outcome(
        words="Hi?", sentence="Go on.", source="phrased", reason=None, phrasing=0.5, voicing=0.2, waited=0.1
    )
    assert chosen(outcome, 3.0) == AcknowledgementChosen(
        words="Hi?", sentence="Go on.", source="phrased", reason=None, phrasing=0.5, voicing=0.2, waited=0.1, at=3.0
    )


async def test_an_outcome_told_to_the_bridge_reaches_the_telemetry() -> None:
    told = Told()
    outcome = Outcome(
        words="Hi?", sentence=None, source="routed", reason="late", phrasing=None, voicing=None, waited=0.1
    )
    bridge_of(Voices(), language(None), told.reports.append).tell(outcome)
    assert [type(report) for report in told.reports] == [AcknowledgementChosen]


async def test_the_router_says_the_acknowledgement_by_default() -> None:
    assert neutral(await said(Told().opening(settings())))


async def test_claude_code_falls_back_on_the_router_named_by_the_settings(tmp_path: Path) -> None:
    claude = settings(adapter="claude_code", claude_code={"executable": str(tmp_path / "absent")})
    assert neutral(await said(Told().opening(claude, WORDING)))


async def test_a_fallback_that_is_the_adapter_is_opened_once_with_nothing_behind(tmp_path: Path) -> None:
    claude = settings(
        adapter="claude_code", fallback="claude_code", claude_code={"executable": str(tmp_path / "absent")}
    )
    assert await said(Told().opening(claude, WORDING)) is None
