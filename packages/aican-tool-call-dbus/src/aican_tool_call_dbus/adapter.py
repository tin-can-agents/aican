from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from aican_tool_call.settings import TIMEOUT

from aican_tool_call_dbus.settings import SCHEMA, unknown

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_call.ports import ToolCalls

ENGINE: Final = "aican_tool_call_dbus.implementation.dbus.engine:SessionBus"


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusToolCallAdapter:
    address: str | None = None

    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="these tool calls have no setting", detail=key)
            for key in unknown(section)
        ]

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[ToolCalls]:
        bus = cast("Callable[..., ToolCalls]", await anyio.to_thread.run_sync(deferred, ENGINE))
        yield bus(timeout=cast("float", section[TIMEOUT]), address=self.address)
