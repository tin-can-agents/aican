from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem

from aican_tool_watch_dbus.domain.watch import watched_of
from aican_tool_watch_dbus.implementation.following.follower import DbusToolWatch
from aican_tool_watch_dbus.settings import SCHEMA, unknown

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_watch.ports import ToolWatch
    from aican_tool_watch.tools import Tool

    from aican_tool_watch_dbus.implementation.following.follower import Engine

ENGINE: Final = "aican_tool_watch_dbus.implementation.dbus.engine:opened_watch"


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusToolWatchAdapter:
    address: str | None = None

    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="this tool watch has no setting", detail=key)
            for key in unknown(section)
        ]

    def watches(self, tool: Tool, /) -> bool:
        return watched_of(tool) is not None

    @asynccontextmanager
    async def opened(self, _section: Section, context: Context, /) -> AsyncGenerator[ToolWatch]:
        opening = cast(
            "Callable[[str | None, Context], AbstractAsyncContextManager[Engine]]",
            await anyio.to_thread.run_sync(deferred, ENGINE),
        )
        async with opening(self.address, context) as engine:
            yield DbusToolWatch(engine=engine)
