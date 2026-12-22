from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import pytest
from aican_acknowledgement.ports import Bridge, Outcome, Prepare, Refused
from aican_acknowledgement_router.adapter import RouterAcknowledgementAdapter
from aican_kernel.adapter import Section
from aican_testing.acknowledgement_conformance import AcknowledgementConformance
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing

pytestmark = pytest.mark.anyio

NOTHING: Section = {}


class TestRouterConforms(AcknowledgementConformance, AdapterConformance):
    @pytest.fixture
    def acknowledgement_adapter(self) -> RouterAcknowledgementAdapter:
        return RouterAcknowledgementAdapter()

    @pytest.fixture
    def acknowledgement_section(self) -> Section:
        return NOTHING

    @pytest.fixture
    def adapter(self, acknowledgement_adapter: RouterAcknowledgementAdapter) -> RouterAcknowledgementAdapter:
        return acknowledgement_adapter

    @pytest.fixture
    def section(self) -> Section:
        return {"sentences": {}}

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


@dataclass(slots=True)
class Voices:
    followed: list[Prepare] = field(default_factory=list)

    @asynccontextmanager
    async def following(self, prepare: Prepare, /) -> AsyncGenerator[None]:
        self.followed.append(prepare)
        yield

    async def whole(self, sentence: str, /) -> bytes | None:
        return sentence.encode()


def review(text: str, /, *, last: str | None) -> str | Refused:
    return text if last is None else last


def told(_outcome: Outcome, /) -> None:
    pass


def first(pool: Sequence[str]) -> str:
    return pool[0]


async def test_the_router_follows_the_voices_from_the_moment_it_is_joined() -> None:
    voices = Voices()
    bridge = Bridge(voices=voices, review=review, tell=told, fallback=None)
    adapter = RouterAcknowledgementAdapter(draw=first)
    async with (
        adapter.opened({"sentences": {}}, context("acknowledgement", {"sentences": {}})) as joinable,
        joinable.joined(bridge),
    ):
        assert len(voices.followed) == 1


def test_it_is_available_everywhere() -> None:
    assert RouterAcknowledgementAdapter().available()


def test_a_setting_given_to_it_is_a_problem() -> None:
    assert [problem.detail for problem in RouterAcknowledgementAdapter().problems({"wait": 1.0})] == ["wait"]
