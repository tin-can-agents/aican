from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import pytest
from aican_assistant.ports import AssistantPeer, Bridge, Converse
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.assistant_conformance import AssistantConformance, misshapen, unfilled, unknown_live_keys


class Refusal:
    def hoist(self) -> None:
        pass

    def lower(self) -> bool:
        return False


@dataclass(frozen=True)
class Peer:
    unanswered_after: float = 1.0

    @property
    def attributes(self) -> dict[str, str]:
        return {}

    @property
    def tool_refusal(self) -> Refusal:
        return Refusal()

    async def serve(self, bridge: Bridge, converse: Converse, /) -> None:
        del bridge, converse


@dataclass(frozen=True)
class Adapter:
    reloadable: frozenset[str] = frozenset({"wait"})

    @property
    def schema(self) -> Schema:
        return {"type": "object", "properties": {"wait": {"type": "number", "description": "A wait."}}}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[AssistantPeer]:
        yield Peer()


class TestAConformingAssistant(AssistantConformance):
    @pytest.fixture
    def assistant_adapter(self) -> Adapter:
        return Adapter()

    @pytest.fixture
    def assistant_section(self) -> Section:
        return {}


def test_something_else_than_an_adapter_does_not_fill_the_port() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]


def test_a_live_key_that_is_no_setting_is_told() -> None:
    assert unknown_live_keys(Adapter(reloadable=frozenset({"other"}))) == [
        "other applies on a reload and is not a setting"
    ]


def test_something_else_than_a_peer_is_told() -> None:
    assert misshapen(object()) == ["what is opened does not fill the port"]


def test_a_wait_that_is_not_positive_is_told() -> None:
    assert misshapen(Peer(unanswered_after=0.0)) == ["the wait for an unanswering assistant is not positive"]
