from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem

from aican_local_control_dbus.settings import SCHEMA, unknown

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Context, Schema, Section
    from aican_local_control.ports import LocalControl

ENGINE: Final = "aican_local_control_dbus.implementation.dbus.engine:opened_control"


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusLocalControlAdapter:
    address: str | None = None

    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="this local control has no setting", detail=key)
            for key in unknown(section)
        ]

    @asynccontextmanager
    async def opened(self, _section: Section, context: Context, /) -> AsyncGenerator[LocalControl]:
        opening = cast(
            "Callable[[str | None, Context], AbstractAsyncContextManager[LocalControl]]",
            await anyio.to_thread.run_sync(deferred, ENGINE),
        )
        async with opening(self.address, context) as control:
            yield control
