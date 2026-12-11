from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.events import Failed
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_transport_livekit.domain.admission import Admission
from aican_transport_livekit.domain.suite import SUITES
from aican_transport_livekit.implementation.disk.phones import phones_file
from aican_transport_livekit.implementation.hpke.call_key import new_call_key, wrapped
from aican_transport_livekit.implementation.jwt.token import Minter
from aican_transport_livekit.implementation.rtc.transport import CallLostError, Connecting, LiveKit, Room, Ticket
from aican_transport_livekit.settings import LiveKitSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_transport.ports import Transport

    from aican_transport_livekit.domain.envelope import Phone

type Tickets = Callable[[], Awaitable[Ticket]]

TOKEN_LIFETIME: Final = 300
ENGINE: Final = "aican_transport_livekit.implementation.rtc.engine:connected"
NO_KEY: Final = Problem(
    category=Category.COULD_NOT_START,
    message="no phone is paired, so the call could not be encrypted and the bridge refuses to carry it in clear",
    detail="",
)


class UnencryptedCallError(Exception):
    pass


def paired(settings: LiveKitSettings) -> tuple[Phone, ...]:
    return phones_file(settings.phones).load()


def _tickets(settings: LiveKitSettings, phones: Callable[[LiveKitSettings], tuple[Phone, ...]]) -> Tickets:
    token = Minter(
        admission=Admission(
            room=settings.room, identity=settings.identity, issuer=settings.api_key, lifetime=TOKEN_LIFETIME
        ),
        secret=settings.api_secret.get_secret_value(),
    )

    async def ticket() -> Ticket:
        key = new_call_key()
        recipients = await anyio.to_thread.run_sync(phones, settings)
        if not recipients:
            raise CallLostError(NO_KEY.message)
        return Ticket(
            url=settings.url, token=token(), key=key, attributes=wrapped(key, SUITES, recipients, settings.room)
        )

    return ticket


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
    phones: Callable[[LiveKitSettings], tuple[Phone, ...]] = paired
    connecting: Callable[[int], Connecting] = engine

    @property
    def schema(self) -> Schema:
        return LiveKitSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = LiveKitSettings.model_validate(dict(section))
        except ValidationError as error:
            return _problems(error)
        return []

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Transport]:
        settings = LiveKitSettings.model_validate(dict(section))
        if not await anyio.to_thread.run_sync(self.phones, settings):
            await context.publish(Failed(brick=context.brick, problem=NO_KEY))
            raise UnencryptedCallError(NO_KEY.message)
        livekit = LiveKit(
            connecting=await anyio.to_thread.run_sync(self.connecting, settings.queue_size_ms),
            tickets=_tickets(settings, self.phones),
            clock=context.clock,
            publish=context.publish,
            brick=context.brick,
        )
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(livekit.run)
            yield livekit
            tasks.cancel_scope.cancel()
