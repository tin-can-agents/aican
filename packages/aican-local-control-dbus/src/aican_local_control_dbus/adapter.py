from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast, override

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from aican_local_control.ports import LocalControl, LocalControlAdapter

from aican_local_control_dbus.settings import SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Context, Schema, Section

ENGINE: Final = "aican_local_control_dbus.engine:opened_control"


class DbusLocalControlAdapter(LocalControlAdapter):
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
            Problem(category=Category.COULD_NOT_START, message="this local control has no setting", detail=key)
            for key in sorted(section)
        ]

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, context: Context, /) -> AsyncGenerator[LocalControl]:
        opening = cast(
            "Callable[[str | None, Context], AbstractAsyncContextManager[LocalControl]]",
            await anyio.to_thread.run_sync(deferred, ENGINE),
        )
        async with opening(self.address, context) as control:
            yield control
