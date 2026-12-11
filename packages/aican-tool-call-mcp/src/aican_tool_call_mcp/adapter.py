import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_tool_call_mcp.domain.served import served_by
from aican_tool_call_mcp.settings import McpSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_call.ports import Action, ToolCalls
    from aican_tool_call.standards import Standard

ENGINE: Final = "aican_tool_call_mcp.implementation.stdio.client:StdioCalls"


@dataclass(frozen=True, slots=True, kw_only=True)
class McpToolCallAdapter:
    @property
    def schema(self) -> Schema:
        return McpSettings.model_json_schema()

    @property
    def standards(self) -> tuple[Standard, ...]:
        return ()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = McpSettings.model_validate(dict(section))
        except ValidationError as error:
            return [
                Problem(
                    category=Category.COULD_NOT_START,
                    message=detail["msg"],
                    detail=".".join(str(part) for part in detail["loc"]),
                )
                for detail in error.errors(include_url=False, include_input=False, include_context=False)
            ]
        return []

    def runs(self, action: Action, /) -> bool:
        return served_by(action) is not None

    def answers(self, _action: Action, /) -> bool:
        return False

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[ToolCalls]:
        settings = McpSettings.model_validate(dict(section))
        calls = cast("Callable[..., ToolCalls]", await anyio.to_thread.run_sync(deferred, ENGINE))
        yield calls(timeout=settings.timeout, errlog=sys.stderr)
