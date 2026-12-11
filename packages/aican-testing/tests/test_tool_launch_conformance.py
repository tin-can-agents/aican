from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Final

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.tool_launch_conformance import (
    ToolLaunchConformance,
    claimed,
    passed_on,
    unclaimed,
    unfilled,
    unrefused,
    untargeted,
)
from aican_tool_launch.ports import Action, Failed, Launch, Outcome, Started, ToolLaunch
from aican_tool_launch.targets import Refused, given_targets

ACTION: Final[Action] = {"kind": "known"}


class Nothing:
    async def launch(self, launch: Launch, /) -> Outcome:
        return Failed(reason=f"nothing launches {launch.action}")


@dataclass(frozen=True, slots=True, kw_only=True)
class NothingAdapter:
    kinds: tuple[str, ...] = ("known",)
    taking: tuple[str, ...] | None = None

    @property
    def schema(self) -> Schema:
        return {"properties": {}}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    def runs(self, action: Action, /) -> bool:
        return action["kind"] in self.kinds

    def targets(self, _action: Action, arguments: Mapping[str, object], /) -> tuple[str, ...] | Refused:
        return given_targets(arguments) if self.taking is None else self.taking

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolLaunch]:
        yield Nothing()


class TestALaunchOfNothingConforms(ToolLaunchConformance):
    @pytest.fixture
    def tool_launch_adapter(self) -> NothingAdapter:
        return NothingAdapter()

    @pytest.fixture
    def tool_launch_section(self) -> Section:
        return {}

    @pytest.fixture
    def tool_launch_action(self) -> Action:
        return ACTION


def test_an_object_that_is_no_adapter_is_found() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]


def test_an_adapter_that_says_it_launches_anything_is_found() -> None:
    assert claimed(NothingAdapter(kinds=("nothing-any-adapter-launches",))) == [
        "the adapter says it launches a command of no known kind"
    ]


def test_an_adapter_that_does_not_say_what_it_launches_is_found() -> None:
    assert unclaimed(NothingAdapter(kinds=()), ACTION) == ["the adapter does not say it launches {'kind': 'known'}"]


def test_an_adapter_that_gives_targets_of_its_own_is_found() -> None:
    assert untargeted(NothingAdapter(taking=("/a.ogg",)), ACTION) == ["a launch without targets is given ('/a.ogg',)"]


def test_an_adapter_that_takes_an_option_is_found() -> None:
    assert passed_on(NothingAdapter(taking=("--help",)), ACTION) == ["an option is taken for a target: ('--help',)"]


def test_a_launch_told_as_started_is_found() -> None:
    assert unrefused(Started()) == ["a command the adapter does not launch is not told as failed: Started()"]
