from collections.abc import Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.events import Failed
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_transport_livekit.implementation.rtc.transport import Connecting, LiveKit, Room, Ticket
from aican_transport_livekit.settings import LiveKitSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_transport.ports import Transport

type Tickets = Callable[[], Ticket]

ENGINE: Final = "aican_transport_livekit.implementation.rtc.engine:connected"
NO_KEY: Final = Problem(
    category=Category.COULD_NOT_START,
    message="no phone is paired, so the call could not be encrypted and the bridge refuses to carry it in clear",
    detail="",
)


class UnencryptedCallError(Exception):
    pass


def no_tickets(_settings: LiveKitSettings) -> Tickets | None:
    return None


def engine(queue_size_ms: int) -> Connecting:
    opening = cast("Callable[..., AbstractAsyncContextManager[Room]]", deferred(ENGINE))
    return partial(opening, queue_size_ms=queue_size_ms)


def _problems(error: ValidationError) -> list[Problem]:
    return [
        Problem(
            category=Category.COULD_NOT_START,
            message=detail["msg"],
            detail=".".join(str(part) for part in detail["loc"]),
        )
        for detail in error.errors(include_url=False, include_input=False, include_context=False)
    ]


@dataclass(frozen=True, slots=True, kw_only=True)
class LiveKitTransportAdapter:
    tickets: Callable[[LiveKitSettings], Tickets | None] = no_tickets
    connecting: Callable[[int], Connecting] = engine

    @property
    def schema(self) -> Schema:
        return LiveKitSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            settings = LiveKitSettings.model_validate(dict(section))
        except ValidationError as error:
            return _problems(error)
        return [NO_KEY] if self.tickets(settings) is None else []

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Transport]:
        settings = LiveKitSettings.model_validate(dict(section))
        tickets = self.tickets(settings)
        if tickets is None:
            await context.publish(Failed(brick=context.brick, problem=NO_KEY))
            raise UnencryptedCallError(NO_KEY.message)
        livekit = LiveKit(
            connecting=await anyio.to_thread.run_sync(self.connecting, settings.queue_size_ms),
            tickets=tickets,
            clock=context.clock,
            publish=context.publish,
            brick=context.brick,
        )
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(livekit.run)
            yield livekit
            tasks.cancel_scope.cancel()
