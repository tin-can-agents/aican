from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import override

import anyio
import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.tool_watch_conformance import Nothing, ToolWatchConformance, claimed, unfilled
from aican_tool_watch.ports import ToolWatch, ToolWatchAdapter, Watching
from aican_tool_watch.tools import Tool
from anyio.abc import TaskStatus


class Blind:
    async def serve(
        self,
        _tools: tuple[Tool, ...],
        _watching: Watching,
        /,
        *,
        task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED,
    ) -> None:
        task_status.started()


@dataclass(frozen=True, slots=True, kw_only=True)
class FakeAdapter(ToolWatchAdapter):
    everything: bool = False

    @property
    @override
    def schema(self) -> Schema:
        return {"properties": {}}

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @override
    def watches(self, _tool: Tool, /) -> bool:
        return self.everything

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolWatch]:
        yield Blind()


class TestFakeConforms(ToolWatchConformance):
    @pytest.fixture
    def tool_watch_adapter(self) -> FakeAdapter:
        return FakeAdapter()

    @pytest.fixture
    def tool_watch_section(self) -> Section:
        return {}


def test_an_adapter_of_no_port_does_not_fill_it() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]


def test_an_adapter_that_watches_a_tool_with_no_command_is_found() -> None:
    assert claimed(FakeAdapter(everything=True)) == ["the adapter says it watches a tool with no command"]


def told_everything() -> Nothing:
    watching = Nothing()
    watching.appeared("a", "b", declared=True)
    watching.left("b")
    watching.played("b", active=True, fresh=False)
    return watching


def test_what_nobody_watches_is_told() -> None:
    assert told_everything().told == [
        "a tool nobody watches: a as b, declared True",
        "a tool nobody watches left: b",
        "a status nobody asked for: b, active True, fresh False",
    ]
