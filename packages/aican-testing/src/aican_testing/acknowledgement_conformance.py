from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, ClassVar, Final

import anyio
import pytest
from aican_acknowledgement.ports import Bridge, Outcome, Refused, Request
from aican_acknowledgement.settings import PROMPT, SENTENCES, WARM_UP

from aican_testing.conformance import context, cut_short, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_acknowledgement.ports import Acknowledgement, AcknowledgementAdapter, Cache, Clip, Prepare, Voice
    from aican_kernel.adapter import Section

PCM: Final = b"\x00\x00" * 480
FINGERPRINT: Final = "conformance"
SENTENCE: Final = "Go on."


class _Cache:
    async def __call__(self, sentence: str, /) -> bytes | None:
        await anyio.lowlevel.checkpoint()
        return PCM if sentence else None

    async def prune(self) -> None:
        await anyio.lowlevel.checkpoint()


class _Voice:
    @property
    def fingerprint(self) -> str:
        return FINGERPRINT

    def cache(self, name: str, /) -> Cache:
        del name
        return _Cache()


@dataclass(slots=True)
class _Voices:
    followers: list[Prepare] = field(default_factory=list)

    @asynccontextmanager
    async def following(self, prepare: Prepare, /) -> AsyncGenerator[None]:
        voice: Voice = _Voice()
        self.followers.append(prepare)
        try:
            await prepare(voice, live=FINGERPRINT)
            yield
        finally:
            self.followers.remove(prepare)

    async def whole(self, sentence: str, /) -> bytes | None:
        return await _Cache()(sentence)


def _review(text: str, /, *, last: str | None) -> str | Refused:
    del last
    return text


def _told(outcome: Outcome, /) -> None:
    del outcome


@dataclass(frozen=True, slots=True)
class _Fallback:
    def anticipate(self, _request: Request, /) -> None:
        pass

    def said(self, _sentence: str, /) -> None:
        pass

    async def __call__(self, request: Request, /) -> Clip | None:
        await anyio.lowlevel.checkpoint()
        return (f"{request.fallback}.", PCM)


def _handed(section: Section) -> Section:
    return {**section, SENTENCES: {"neutral": [SENTENCE]}, PROMPT: "Acknowledge.", WARM_UP: "Hello."}


REQUEST: Final = Request(words="Where are we?", route=None, fallback="neutral", voice=FINGERPRINT)


@asynccontextmanager
async def _joined(adapter: AcknowledgementAdapter, section: Section, bridge: Bridge) -> AsyncGenerator[Acknowledgement]:
    async with (
        adapter.opened(_handed(section), context("acknowledgement", _handed(section))) as joinable,
        joinable.joined(bridge) as acknowledgement,
    ):
        yield acknowledgement


def _bridge(voices: _Voices) -> Bridge:
    return Bridge(voices=voices, review=_review, tell=_told, fallback=_Fallback())


async def _acknowledged(adapter: AcknowledgementAdapter, section: Section) -> tuple[Clip | None, int]:
    voices = _Voices()
    async with _joined(adapter, section, _bridge(voices)) as acknowledgement:
        acknowledgement.anticipate(REQUEST)
        acknowledgement.said("Hello.")
        clip = await acknowledgement(REQUEST)
    return clip, len(voices.followers)


class AcknowledgementConformance:
    __test__: ClassVar[bool] = False

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        cls.__test__ = True

    def test_every_setting_is_described(self, acknowledgement_adapter: AcknowledgementAdapter) -> None:
        nothing_wrong(undescribed(acknowledgement_adapter))

    def test_the_section_given_has_no_problem(
        self, acknowledgement_adapter: AcknowledgementAdapter, acknowledgement_section: Section
    ) -> None:
        nothing_wrong(problems(acknowledgement_adapter, acknowledgement_section))

    @pytest.mark.anyio
    async def test_it_acknowledges_with_a_sentence_and_its_voice_and_follows_no_voice_once_left(
        self, acknowledgement_adapter: AcknowledgementAdapter, acknowledgement_section: Section
    ) -> None:
        clip, followers = await _acknowledged(acknowledgement_adapter, acknowledgement_section)
        wrongs = [] if clip is not None and clip[0] and clip[1] else [f"no clip: {clip}"]
        nothing_wrong(wrongs + ([f"{followers} followers left"] if followers else []))

    @pytest.mark.anyio
    async def test_an_adapter_whose_call_is_cut_short_still_closes(
        self, acknowledgement_adapter: AcknowledgementAdapter, acknowledgement_section: Section
    ) -> None:
        opening = _joined(acknowledgement_adapter, acknowledgement_section, _bridge(_Voices()))
        await cut_short(opening, lambda acknowledgement: acknowledgement(REQUEST))
