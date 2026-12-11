from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from ctypes.util import find_library
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

import anyio
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_transport_mumble.implementation.mumble.connection import Access, stay_connected
from aican_transport_mumble.implementation.mumble.transport import Client, Mumble
from aican_transport_mumble.settings import MumbleSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_transport.ports import Transport

type Connecting = Callable[[Access, Callable[[Client], Awaitable[None]]], Awaitable[None]]


def _access(settings: MumbleSettings) -> Access:
    return Access(
        host=settings.host,
        port=settings.port,
        username=settings.username,
        password=settings.password.get_secret_value(),
        server_certificate=settings.server_certificate,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class MumbleTransportAdapter:
    connecting: Connecting = stay_connected

    @property
    def schema(self) -> Schema:
        return MumbleSettings.model_json_schema()

    def available(self) -> bool:
        return find_library("opus") is not None

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = MumbleSettings.model_validate(dict(section))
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

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Transport]:
        settings = MumbleSettings.model_validate(dict(section))
        mumble = Mumble(
            connection=partial(self.connecting, _access(settings)),
            clock=context.clock,
            publish=context.publish,
            brick=context.brick,
        )
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(mumble.run)
            yield mumble
            tasks.cancel_scope.cancel()
