from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from typing import TYPE_CHECKING

import anyio

from aican_kernel.events import Event

if TYPE_CHECKING:
    from anyio.streams.memory import MemoryObjectReceiveStream

type _Delivery = Callable[[Event], Awaitable[None]]


class Bus:
    def __init__(self, *, buffer: int) -> None:
        self._buffer: int = buffer
        self._deliveries: list[_Delivery] = []

    async def publish(self, event: Event, /) -> None:
        for deliver in tuple(self._deliveries):
            await deliver(event)

    @asynccontextmanager
    async def subscribed[E: Event](self, kind: type[E], /) -> AsyncGenerator[MemoryObjectReceiveStream[E]]:
        send, receive = anyio.create_memory_object_stream[E](self._buffer)

        async def deliver(event: Event) -> None:
            if isinstance(event, kind):
                with suppress(anyio.BrokenResourceError, anyio.ClosedResourceError):
                    await send.send(event)

        self._deliveries.append(deliver)
        try:
            with send, receive:
                yield receive
        finally:
            self._deliveries.remove(deliver)
