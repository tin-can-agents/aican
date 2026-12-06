from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast, override

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from aican_tool_watch.ports import ToolWatch, ToolWatchAdapter

from aican_tool_watch_dbus.settings import SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Context, Schema, Section

ENGINE: Final = "aican_tool_watch_dbus.engine:opened_watch"


class DbusToolWatchAdapter(ToolWatchAdapter):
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
            Problem(category=Category.COULD_NOT_START, message="this tool watch has no setting", detail=key)
            for key in sorted(section)
        ]

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, context: Context, /) -> AsyncGenerator[ToolWatch]:
        opening = cast(
            "Callable[[str | None, Context], AbstractAsyncContextManager[ToolWatch]]",
            await anyio.to_thread.run_sync(deferred, ENGINE),
        )
        async with opening(self.address, context) as watch:
            yield watch
