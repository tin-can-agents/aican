from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.tool_call_conformance import ToolCallConformance, claimed, unfilled, unnamed, unrefused
from aican_tool_call.ports import Action, Call, Done, Failed, NoOpening, Outcome, Presence, ToolCalls
from aican_tool_call.standards import Aim, Standard, StandardOrder

STANDARD = Standard(
    prefix="org.example",
    domain="media_player",
    orders=(StandardOrder(intent=None, command="Play", undoable=True, direct=True, level=None, aim=Aim.NAMED),),
)


class Nobody:
    async def call(self, call: Call, /) -> Outcome:
        return Failed(reason=f"nobody runs {call.action}")

    async def presence(self, _actions: tuple[Action, ...], /) -> Presence | Failed:
        return Failed(reason="nobody is there")

    async def taken(self, name: str, /) -> Outcome:
        return Failed(reason=name)

    async def open_targets(self, _actions: tuple[Action, ...], _targets: tuple[str, ...], /) -> Outcome | NoOpening:
        return NoOpening()


@dataclass(frozen=True, slots=True, kw_only=True)
class NobodyAdapter:
    standards: tuple[Standard, ...] = (STANDARD,)
    everything: bool = False

    def runs(self, _action: Action, /) -> bool:
        return self.everything

    def answers(self, _action: Action, /) -> bool:
        return False

    @property
    def schema(self) -> Schema:
        return {"properties": {}}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolCalls]:
        yield Nobody()


class TestToolCallsConform(ToolCallConformance):
    @pytest.fixture
    def tool_call_adapter(self) -> NobodyAdapter:
        return NobodyAdapter()

    @pytest.fixture
    def tool_call_section(self) -> Section:
        return {}


def test_an_object_that_is_no_adapter_is_found() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]


def test_a_command_told_as_done_by_nobody_is_found() -> None:
    assert unrefused(Done(value=None)) == ["a command the adapter does not run is not told as failed: Done(value=None)"]


def test_an_adapter_that_says_it_runs_anything_is_found() -> None:
    assert claimed(NobodyAdapter(everything=True)) == ["the adapter says it runs a command of no known kind"]


def test_a_standard_whose_order_runs_no_command_is_found() -> None:
    nothing = replace(STANDARD, orders=(replace(STANDARD.orders[0], command=""),))
    assert unnamed(NobodyAdapter(standards=(nothing,))) == ["an order of the standard org.example runs no command"]
