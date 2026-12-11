from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem

from aican_tool_server_mcp.settings import SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_server.ports import ToolServer

SERVER: Final = "aican_tool_server_mcp.implementation.stdio.server:StdioServer"


@dataclass(frozen=True, slots=True, kw_only=True)
class McpToolServerAdapter:
    stdin: anyio.AsyncFile[str] | None = None
    stdout: anyio.AsyncFile[str] | None = None

    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="this tool server has no setting", detail=key)
            for key in sorted(section)
        ]

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolServer]:
        server = cast("Callable[..., ToolServer]", await anyio.to_thread.run_sync(deferred, SERVER))
        yield server(stdin=self.stdin, stdout=self.stdout)
