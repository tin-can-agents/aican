from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from aican_tool_server.ports import ToolServer
from mcp import types
from mcp.server.lowlevel.server import Server
from mcp.server.stdio import stdio_server

if TYPE_CHECKING:
    import anyio
    from aican_tool_server.ports import Catalogue, Command, Hints
    from mcp.server.context import ServerRequestContext


def _annotations(hints: Hints) -> types.ToolAnnotations | None:
    annotations = types.ToolAnnotations(
        read_only_hint=hints.read_only,
        destructive_hint=hints.destructive,
        idempotent_hint=hints.idempotent,
        open_world_hint=hints.open_world,
    )
    return None if annotations == types.ToolAnnotations() else annotations


def _tool(command: Command) -> types.Tool:
    return types.Tool(
        name=command.name,
        title=command.title,
        description=command.description or None,
        input_schema=dict(command.parameters),
        annotations=_annotations(command.hints),
    )


def mcp_server(catalogue: Catalogue) -> Server[object]:
    async def list_tools(
        _context: ServerRequestContext[object], _params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=list(map(_tool, catalogue.commands())))

    async def call_tool(
        _context: ServerRequestContext[object], params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        answer = await catalogue.call(params.name, params.arguments or {})
        return types.CallToolResult(content=[types.TextContent(type="text", text=answer.text)], is_error=answer.failed)

    return Server(
        catalogue.alias,
        version=catalogue.version,
        title=catalogue.alias,
        instructions=catalogue.instructions,
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class StdioServer(ToolServer):
    stdin: anyio.AsyncFile[str] | None
    stdout: anyio.AsyncFile[str] | None

    @override
    async def serve(self, catalogue: Catalogue, /) -> None:
        server = mcp_server(catalogue)
        async with stdio_server(self.stdin, self.stdout) as (read, write):
            await server.run(read, write, server.create_initialization_options())
