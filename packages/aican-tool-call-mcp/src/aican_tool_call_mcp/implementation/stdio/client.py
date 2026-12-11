import tempfile
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol, override

import anyio
from aican_tool_call.ports import Call, Failed, Outcome, ToolCalls
from mcp import Client, types
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.shared.exceptions import MCPError

from aican_tool_call_mcp.domain.served import Offered, Served, outcome_of, served_by, unaccepted

if TYPE_CHECKING:
    from typing import TextIO

LARGEST_PAGES: Final = 100
FAILURES: Final = (OSError, MCPError, RuntimeError, ValueError)


class Server(Protocol):
    async def list_tools(self, *, cursor: str | None = None) -> types.ListToolsResult: ...
    async def call_tool(self, name: str, arguments: dict[str, object] | None = None) -> types.CallToolResult: ...


type Connect = Callable[[], AbstractAsyncContextManager[Server]]


async def offered_by(server: Server) -> tuple[Offered, ...]:
    offered: list[Offered] = []
    cursor: str | None = None
    for _ in range(LARGEST_PAGES):
        page = await server.list_tools(cursor=cursor)
        offered.extend(Offered(name=tool.name, parameters=tool.input_schema) for tool in page.tools)
        cursor = page.next_cursor
        if cursor is None:
            break
    return tuple(offered)


async def _asked(server: Server, served: Served, call: Call) -> Outcome:
    refused = unaccepted(Offered(name=served.name, parameters=call.parameters), await offered_by(server))
    if refused is not None:
        return refused
    result = await server.call_tool(served.name, dict(call.arguments))
    texts = tuple(each.text for each in result.content if isinstance(each, types.TextContent))
    return outcome_of(served.name, texts, failed=result.is_error)


def _first(error: BaseException) -> BaseException:
    return _first(error.exceptions[0]) if isinstance(error, BaseExceptionGroup) else error


async def called(connect: Connect, served: Served, call: Call) -> Outcome:
    try:
        async with connect() as server:
            return await _asked(server, served, call)
    except FAILURES as error:
        return Failed(reason=f"its server failed: {error}")
    except ExceptionGroup as group:
        failure = group.subgroup(FAILURES)
        if failure is None:
            raise
        return Failed(reason=f"its server failed: {_first(failure)}")


@dataclass(frozen=True, slots=True, kw_only=True)
class StdioCalls(ToolCalls):
    timeout: float
    errlog: TextIO

    @override
    async def call(self, call: Call, /) -> Outcome:
        served = served_by(call.action)
        if served is None:
            return Failed(reason="this command is not a tool of an MCP server")
        with tempfile.TemporaryDirectory(prefix="aican-mcp-") as empty, anyio.move_on_after(self.timeout):
            parameters = StdioServerParameters(command=served.command, args=list(served.args), cwd=empty)
            return await called(lambda: Client(stdio_client(parameters, errlog=self.errlog)), served, call)
        return Failed(reason=f"{served.name} did not answer within {self.timeout} s")
