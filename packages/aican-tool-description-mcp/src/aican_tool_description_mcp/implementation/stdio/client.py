import tempfile
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol, override

import anyio
from aican_tool_description.commands import NO_HINTS, Command, Hints, Listed, Unlisted
from aican_tool_description.ports import ToolDescription
from aican_tool_description.tools import Publications
from mcp import Client
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.shared.exceptions import MCPError

from aican_tool_description_mcp.domain.server import server_of

if TYPE_CHECKING:
    from typing import TextIO

    from aican_tool_description.commands import Listing
    from aican_tool_description.tools import Server, Tool
    from mcp import types

SOURCE: Final = "mcp"
KIND: Final = "mcp-tool"
LARGEST_PAGES: Final = 100


def _hints(annotations: types.ToolAnnotations | None) -> Hints:
    if annotations is None:
        return NO_HINTS
    return Hints(
        read_only=annotations.read_only_hint,
        destructive=annotations.destructive_hint,
        idempotent=annotations.idempotent_hint,
        open_world=annotations.open_world_hint,
    )


def _title(tool: types.Tool) -> str:
    annotated = tool.annotations.title if tool.annotations else None
    return tool.title or annotated or tool.name


def command_of(tool: types.Tool, server: Server) -> Command:
    return Command(
        name=tool.name,
        title=_title(tool),
        description=tool.description or "",
        parameters=tool.input_schema,
        hints=_hints(tool.annotations),
        action={"kind": KIND, "name": tool.name, "command": server.command, "args": list(server.args)},
    )


class Lister(Protocol):
    async def list_tools(self, *, cursor: str | None = None) -> types.ListToolsResult: ...


type Connect = Callable[[], AbstractAsyncContextManager[Lister]]


async def all_tools(client: Lister) -> list[types.Tool]:
    tools: list[types.Tool] = []
    cursor: str | None = None
    for _ in range(LARGEST_PAGES):
        page = await client.list_tools(cursor=cursor)
        tools.extend(page.tools)
        cursor = page.next_cursor
        if cursor is None:
            break
    return tools


FAILURES: Final = (OSError, MCPError)


def _first(error: BaseException) -> BaseException:
    if not isinstance(error, BaseExceptionGroup):
        return error
    return _first(error.exceptions[0])


async def listing(connect: Connect) -> list[types.Tool] | str:
    try:
        async with connect() as client:
            return await all_tools(client)
    except FAILURES as error:
        return f"server failed: {error}"
    except ExceptionGroup as group:
        failure = group.subgroup(FAILURES)
        if failure is None:
            raise
        return f"server failed: {_first(failure)}"


@dataclass(frozen=True, slots=True, kw_only=True)
class StdioDescription(ToolDescription):
    timeout: float
    errlog: TextIO

    async def _listed(self, command: str, args: tuple[str, ...]) -> list[types.Tool] | str:
        with tempfile.TemporaryDirectory(prefix="aican-mcp-") as empty:
            server = StdioServerParameters(command=command, args=list(args), cwd=empty)
            tools: list[types.Tool] | str = "no answer in time"
            with anyio.move_on_after(self.timeout):
                tools = await listing(lambda: Client(stdio_client(server, errlog=self.errlog)))
        return tools

    @override
    async def commands(self, tool: Tool, /) -> Listing:
        server = server_of(tool)
        if server is None:
            return Unlisted(source=SOURCE, reason="no MCP server declared")
        tools = await self._listed(server.command, server.args)
        if isinstance(tools, str):
            return Unlisted(source=SOURCE, reason=tools)
        return Listed(source=SOURCE, commands=tuple(command_of(tool, server) for tool in tools), note="")

    @override
    async def publications(self, tool: Tool, /) -> Publications:
        server = server_of(tool)
        programs = {} if server is None else {SOURCE: server.command}
        return Publications(programs=programs, documents={})
