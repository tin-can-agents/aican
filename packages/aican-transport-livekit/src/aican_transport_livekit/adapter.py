import time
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
from aican_transport_livekit.domain.envelope import Join
from aican_transport_livekit.domain.suite import ML_DSA_87, SUITES
from aican_transport_livekit.implementation.disk.phones import phones_file
from aican_transport_livekit.implementation.disk.signing_key import signing_key
from aican_transport_livekit.implementation.hpke.call_key import Envelopes, Sign, new_call, new_call_key
from aican_transport_livekit.implementation.jws.signature import Signer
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


def signer(settings: LiveKitSettings) -> Sign:
    return Signer(signing={ML_DSA_87: signing_key(settings.signing_key).sign})


def _tickets(settings: LiveKitSettings, phones: Callable[[LiveKitSettings], tuple[Phone, ...]], sign: Sign) -> Tickets:
    token = Minter(
        admission=Admission(
            room=settings.room, identity=settings.identity, issuer=settings.api_key, lifetime=TOKEN_LIFETIME
        ),
        secret=settings.api_secret.get_secret_value(),
    )
    envelopes = Envelopes(sign=sign, suites=SUITES)

    async def ticket() -> Ticket:
        recipients = await anyio.to_thread.run_sync(phones, settings)
        if not recipients:
            raise CallLostError(NO_KEY.message)
        key = new_call_key()
        join = Join(call=new_call(), room=settings.room, at=int(time.time()))
        return Ticket(url=settings.url, token=token(), key=key, attributes=envelopes(key, recipients, join))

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
    signer: Callable[[LiveKitSettings], Sign] = signer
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
            tickets=_tickets(settings, self.phones, await anyio.to_thread.run_sync(self.signer, settings)),
            clock=context.clock,
            publish=context.publish,
            brick=context.brick,
        )
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(livekit.run)
            yield livekit
            tasks.cancel_scope.cancel()
