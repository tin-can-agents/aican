from typing import TYPE_CHECKING, Final

import anyio

from aican_transport_mumble.domain.waiting import NOTHING_WAITING, Waiting, put, taken

if TYPE_CHECKING:
    from aican_transport.received import Received

QUEUE: Final = 256


class Inbox:
    def __init__(self, bound: int) -> None:
        self._waiting: Waiting = NOTHING_WAITING
        self._bound: int = bound
        self._arrived: anyio.Event = anyio.Event()

    def put(self, item: Received) -> None:
        self._waiting = put(self._waiting, item, self._bound)
        self._arrived.set()

    async def next(self) -> Received:
        while (found := taken(self._waiting)) is None:
            self._arrived = anyio.Event()
            await self._arrived.wait()
        received, self._waiting = found
        return received
