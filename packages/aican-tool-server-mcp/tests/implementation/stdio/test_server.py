import io
import json
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Final, cast, override

import anyio
import pytest
from aican_testing.tool_server_conformance import PLAY, Player
from aican_tool_server.ports import Answer, Hints
from aican_tool_server_mcp.implementation.stdio.server import StdioServer, mcp_server
from mcp import Client, types

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_tool_server.ports import Command

pytestmark = pytest.mark.anyio

HANDSHAKE: Final = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "agent", "version": "0"}},
}
SEEK: Final = replace(
    PLAY, name="seek", description="", hints=Hints(read_only=False, destructive=False, idempotent=True, open_world=True)
)


@dataclass(frozen=True, slots=True)
class Refusing(Player):
    reason: str = "not running"

    @override
    async def call(self, name: str, arguments: Mapping[str, object], /) -> Answer:
        _ = await super(Refusing, self).call(name, arguments)
        return Answer(text=self.reason, failed=True)


@dataclass(frozen=True, slots=True)
class Seeking(Player):
    offered: tuple[Command, ...] = field(default=(SEEK,))

    @override
    def commands(self) -> tuple[Command, ...]:
        return self.offered


async def listed(catalogue: Player) -> types.Tool:
    async with Client(mcp_server(catalogue)) as client:
        return (await client.list_tools()).tools[0]


async def called(catalogue: Player, name: str, arguments: dict[str, object]) -> tuple[str, bool]:
    async with Client(mcp_server(catalogue)) as client:
        result = await client.call_tool(name, arguments)
    content = cast("types.TextContent", result.content[0])
    return content.text, result.is_error


async def identity(catalogue: Player) -> tuple[str, str | None, str, str | None]:
    async with Client(mcp_server(catalogue)) as client:
        info = client.server_info
        instructions = client.instructions
    assert info is not None
    return info.name, info.title, info.version, instructions


async def test_a_command_is_listed_as_a_tool_with_its_name_title_description_and_parameters() -> None:
    tool = await listed(Player())
    assert (tool.name, tool.title, tool.description, tool.input_schema) == (
        "play",
        "Play",
        "Plays what is queued",
        {"type": "object", "properties": {}},
    )


async def test_a_command_without_a_description_has_none() -> None:
    assert (await listed(Seeking())).description is None


async def test_a_command_without_hints_has_no_annotations() -> None:
    assert (await listed(Player())).annotations is None


async def test_every_hint_becomes_an_annotation() -> None:
    assert (await listed(Seeking())).annotations == types.ToolAnnotations(
        read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=True
    )


async def test_a_call_reaches_the_catalogue_with_its_arguments() -> None:
    player = Player()
    _ = await called(player, "play", {"speed": 2})
    assert player.called == [("play", {"speed": 2})]


async def test_an_answer_comes_back_as_text() -> None:
    assert await called(Player(), "play", {}) == ("done", False)


async def test_a_failure_is_an_error_that_says_why() -> None:
    assert await called(Refusing(), "play", {}) == ("not running", True)


async def test_the_server_is_named_after_the_tool_and_tells_its_version_and_instructions() -> None:
    assert await identity(Player()) == ("player", "player", "1.0", "The commands of the player")


async def named_over_stdio(*requests: Mapping[str, object]) -> str:
    written = io.StringIO()
    received = io.StringIO("".join(f"{json.dumps(each)}\n" for each in requests))
    await StdioServer(stdin=anyio.wrap_file(received), stdout=anyio.wrap_file(written)).serve(Player())
    answer = cast("dict[str, dict[str, dict[str, str]]]", json.loads(written.getvalue().splitlines()[0]))
    return answer["result"]["serverInfo"]["name"]


async def test_the_server_answers_over_standard_input_and_output() -> None:
    assert await named_over_stdio(HANDSHAKE) == "player"
