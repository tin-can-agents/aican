from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import override

import anyio
import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.tool_watch_conformance import Nothing, ToolWatchConformance, unfilled
from aican_tool_watch.ports import ToolWatch, ToolWatchAdapter, Watching
from anyio.abc import TaskStatus


class Blind:
    async def serve(self, _watching: Watching, /, *, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED) -> None:
        task_status.started()


class FakeAdapter(ToolWatchAdapter):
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


def told_everything() -> Nothing:
    watching = Nothing()
    _ = (watching.destinations(), watching.activities(), watching.watches("a"))
    _ = watching.owner_changed("a", ":1.1", fresh=True)
    watching.status_read("a", "Playing", fresh=False)
    watching.status_changed(":1.1", "/", "org.example", "Playing")
    return watching


def test_what_nobody_watches_is_told() -> None:
    assert told_everything().told == [
        "a tool nobody watches: a, fresh True",
        "a status nobody asked for: a, fresh False",
        "a change nobody asked for: :1.1",
    ]
