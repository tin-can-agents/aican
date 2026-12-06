from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import cast

import pytest
from aican_acknowledgement.ports import Acknowledgement, Bridge, Clip, Joinable, Outcome, Request
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.acknowledgement_conformance import AcknowledgementConformance


@dataclass(frozen=True, slots=True)
class Writing:
    bridge: Bridge
    sentences: Mapping[str, list[str]]

    def anticipate(self, request: Request, /) -> None:
        if self.bridge.fallback is not None:
            self.bridge.fallback.anticipate(request)

    def said(self, sentence: str, /) -> None:
        if self.bridge.fallback is not None:
            self.bridge.fallback.said(sentence)

    async def __call__(self, request: Request, /) -> Clip | None:
        reviewed = None if self.bridge.review is None else self.bridge.review(self.sentences["neutral"][0], last=None)
        if not isinstance(reviewed, str):
            return None
        pcm = await self.bridge.voices.whole(reviewed)
        self.bridge.tell(
            Outcome(
                words=request.words,
                sentence=reviewed,
                source="phrased",
                reason=None,
                phrasing=None,
                voicing=None,
                waited=0.0,
            )
        )
        return None if pcm is None else (reviewed, pcm)


@dataclass(frozen=True, slots=True)
class Opened:
    sentences: Mapping[str, list[str]]

    @asynccontextmanager
    async def joined(self, bridge: Bridge, /) -> AsyncGenerator[Acknowledgement]:
        async with bridge.voices.following(self._prepare):
            yield Writing(bridge, self.sentences)

    async def _prepare(self, voice: object, /, *, live: str) -> None:
        del voice, live


class WritingAdapter:
    @property
    def schema(self) -> Schema:
        return {"properties": {"url": {"description": "The server."}}}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[Joinable]:
        yield Opened(cast("Mapping[str, list[str]]", section["sentences"]))


class TestAWritingAcknowledgementConforms(AcknowledgementConformance):
    @pytest.fixture
    def acknowledgement_adapter(self) -> WritingAdapter:
        return WritingAdapter()

    @pytest.fixture
    def acknowledgement_section(self) -> Section:
        return {}
