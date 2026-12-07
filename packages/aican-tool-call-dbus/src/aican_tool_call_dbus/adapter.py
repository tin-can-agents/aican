from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast, override

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from aican_tool_call.ports import ToolCallAdapter, ToolCalls
from aican_tool_call.settings import HANDED, TIMEOUT

from aican_tool_call_dbus.settings import SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section

ENGINE: Final = "aican_tool_call_dbus.engine:SessionBus"


class DbusToolCallAdapter(ToolCallAdapter):
    def __init__(self, address: str | None = None) -> None:
        self.address: str | None = address

    @property
    @override
    def schema(self) -> Schema:
        return SCHEMA

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="these tool calls have no setting", detail=key)
            for key in sorted(section.keys() - HANDED)
        ]

    @override
    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[ToolCalls]:
        bus = cast("Callable[..., ToolCalls]", await anyio.to_thread.run_sync(deferred, ENGINE))
        yield bus(timeout=cast("float", section[TIMEOUT]), address=self.address)
