from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import anyio
import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.tool_server_conformance import PLAY, Player, ToolServerConformance, called_unasked, unfilled
from aican_tool_server.ports import Answer, Catalogue, ToolServer


class Silent:
    async def serve(self, _catalogue: Catalogue, /) -> None:
        await anyio.sleep_forever()


class SilentAdapter:
    @property
    def schema(self) -> Schema:
        return {"properties": {}}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolServer]:
        yield Silent()


class TestASilentServerConforms(ToolServerConformance):
    @pytest.fixture
    def tool_server_adapter(self) -> SilentAdapter:
        return SilentAdapter()

    @pytest.fixture
    def tool_server_section(self) -> Section:
        return {}


def test_an_object_that_is_no_adapter_is_found() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]


def test_the_player_presents_its_one_command() -> None:
    assert Player().commands() == (PLAY,)


@pytest.mark.anyio
async def test_the_player_answers_a_call() -> None:
    assert await Player().call("play", {}) == Answer(text="done", failed=False)


@pytest.mark.anyio
async def test_a_call_nobody_asked_for_is_found() -> None:
    player = Player()
    _ = await player.call("play", {})
    assert called_unasked(player) == ["the command play was called though nobody asked"]
