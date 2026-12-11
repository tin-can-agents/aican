from functools import partial
from typing import TYPE_CHECKING, Final

import httpx2
from aican_tool_description.commands import NO_HINTS, Command, Hints
from fastmcp import Client, FastMCP
from fastmcp.server.providers.openapi import MCPType, OpenAPITool, RouteMap
from mcp.types import ToolAnnotations

from aican_tool_description_openapi.domain.document import headers_of

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from aican_tool_description.commands import Json
    from fastmcp.utilities.openapi import HTTPRoute
    from mcp.types import Tool

    from aican_tool_description_openapi.domain.document import Offered

type Run = Callable[[FastMCP[None]], Awaitable[None]]

SILENT: Final = "CRITICAL"
ON_STDIO: Final = partial(FastMCP[None].run_stdio_async, show_banner=False, log_level=SILENT)
KIND: Final = "mcp-tool"
READING: Final = frozenset({"GET", "HEAD", "OPTIONS"})
EVERY_OPERATION: Final = RouteMap(mcp_type=MCPType.TOOL)


def described(route: HTTPRoute, component: object) -> None:
    if isinstance(component, OpenAPITool):
        component.title = route.summary or component.name.replace("_", " ")
        component.annotations = ToolAnnotations(read_only_hint=route.method in READING)


def server_of(
    offered: Offered, secret: str | None, transport: httpx2.AsyncBaseTransport | None = None
) -> FastMCP[None]:
    client = httpx2.AsyncClient(
        base_url=offered.address,
        headers=headers_of(offered, secret),
        follow_redirects=False,
        trust_env=False,
        transport=transport,
    )
    return FastMCP.from_openapi(
        dict(offered.document),
        client=client,
        name="aican",
        route_maps=[EVERY_OPERATION],
        mcp_component_fn=described,
        validate_output=False,
        forward_client_headers=False,
    )


def _command(tool: Tool, action: Mapping[str, Json]) -> Command:
    annotations = tool.annotations
    reading = None if annotations is None else annotations.read_only_hint
    return Command(
        name=tool.name,
        title=tool.title or tool.name,
        description=tool.description or "",
        parameters=tool.input_schema,
        hints=Hints(read_only=True, destructive=None, idempotent=None, open_world=None) if reading else NO_HINTS,
        action={**action, "kind": KIND, "name": tool.name},
    )


async def listed(offered: Offered, action: Mapping[str, Json]) -> tuple[Command, ...] | str:
    try:
        async with Client(server_of(offered, None)) as client:
            return tuple(_command(tool, action) for tool in await client.list_tools())
    except ValueError as error:
        return f"its description cannot be served: {error}"
