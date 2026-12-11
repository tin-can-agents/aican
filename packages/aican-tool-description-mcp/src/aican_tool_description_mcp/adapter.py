import shlex
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from aican_tool_description.ports import Misdeclared
from aican_tool_description.tools import Presented
from pydantic import ValidationError

from aican_tool_description_mcp.domain.server import server_of
from aican_tool_description_mcp.settings import McpKeys, McpSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_description.ports import Keys, ToolDescription
    from aican_tool_description.tools import Server, Tool

CLIENT: Final = "aican_tool_description_mcp.implementation.stdio.client:StdioDescription"


def problems_of(error: ValidationError) -> tuple[Problem, ...]:
    return tuple(
        Problem(
            category=Category.COULD_NOT_START,
            message=detail["msg"],
            detail=".".join(str(part) for part in detail["loc"]),
        )
        for detail in error.errors(include_url=False, include_input=False, include_context=False)
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class McpToolDescriptionAdapter:
    @property
    def schema(self) -> Schema:
        return McpSettings.model_json_schema()

    @property
    def tool_schema(self) -> Schema:
        return McpKeys.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = McpSettings.model_validate(dict(section))
        except ValidationError as error:
            return list(problems_of(error))
        return []

    def declared(self, keys: Keys, /) -> Keys | Misdeclared:
        try:
            return McpKeys.model_validate(dict(keys)).model_dump(mode="json")
        except ValidationError as error:
            return Misdeclared(problems=problems_of(error))

    def presented(self, tool: Tool, /) -> Presented | None:
        server = server_of(tool)
        if server is None:
            return None
        return Presented(ways=(f"the MCP server {shlex.join((server.command, *server.args))}",), drawing=None)

    def access(self, tool: Tool, /) -> Server | None:
        return server_of(tool)

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[ToolDescription]:
        settings = McpSettings.model_validate(dict(section))
        client = cast("Callable[..., ToolDescription]", await anyio.to_thread.run_sync(deferred, CLIENT))
        yield client(timeout=settings.timeout, errlog=sys.stderr)
