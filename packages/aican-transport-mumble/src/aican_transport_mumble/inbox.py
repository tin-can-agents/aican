from collections import deque
from typing import Final

import anyio
from aican_transport.audio import WIDTH
from aican_transport.received import Frame, Overrun, Received

QUEUE: Final = 256


class Inbox:
    def __init__(self, bound: int) -> None:
        self._items: deque[Received] = deque()
        self._bound: int = bound
        self._frames: int = 0
        self._dropped: int = 0
        self._arrived: anyio.Event = anyio.Event()

    def put(self, item: Received) -> None:
        if isinstance(item, Frame):
            if self._frames == self._bound:
                self._drop_the_oldest()
            self._frames += 1
        self._items.append(item)
        self._arrived.set()

    def _drop_the_oldest(self) -> None:
        oldest = next(each for each in self._items if isinstance(each, Frame))
        self._items.remove(oldest)
        self._frames -= 1
        self._dropped += len(oldest.pcm) // WIDTH

    async def next(self) -> Received:
        while not self._items:
            self._arrived = anyio.Event()
            await self._arrived.wait()
        if self._dropped:
            dropped, self._dropped = self._dropped, 0
            return Overrun(dropped=dropped)
        item = self._items.popleft()
        if isinstance(item, Frame):
            self._frames -= 1
        return item
