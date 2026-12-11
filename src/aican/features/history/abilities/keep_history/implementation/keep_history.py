import logging
from contextlib import aclosing, asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import anyio

from aican.features.history.abilities.keep_history.domain.message import line_of, oldest_kept

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator, Callable
    from contextlib import AbstractAsyncContextManager
    from datetime import datetime

    from anyio.streams.memory import MemoryObjectSendStream

    from aican.features.history.abilities.keep_history.domain.message import Message
    from aican.features.history.abilities.keep_history.domain.ports import Conversation, Store

MOST_BEHIND: Final = 10_000

logger = logging.getLogger(__name__)


async def _chained(past: tuple[str, ...], live: AsyncIterable[str]) -> AsyncGenerator[str]:
    for line in past:
        yield line
    async for line in live:
        yield line


@dataclass(slots=True, kw_only=True)
class History:
    store: Store
    now: Callable[[], datetime]
    days: int
    most_behind: int = MOST_BEHIND
    _lock: anyio.Lock = field(default_factory=anyio.Lock)
    _followers: list[MemoryObjectSendStream[str]] = field(default_factory=list)
    _current: str | None = None

    async def keep(self, messages: AsyncIterable[Message]) -> None:
        async for message in messages:
            line = line_of(message)
            async with self._lock:
                await self._stored(message.conversation, line)
                self._current = message.conversation
                for follower in tuple(self._followers):
                    self._offer(follower, line)

    async def _stored(self, conversation: str, line: str) -> None:
        try:
            await self.store.keep(conversation, line)
        except OSError as error:
            logger.warning("the agent's output could not be kept in the history: %s", error.strerror)

    def _offer(self, follower: MemoryObjectSendStream[str], line: str) -> None:
        try:
            follower.send_nowait(line)
        except anyio.WouldBlock:
            logger.warning("an output of the agent is %d messages behind: it is dropped", self.most_behind)
            self._followers.remove(follower)
            follower.close()

    async def purge_every(self, seconds: float) -> None:
        while True:
            async with self._lock:
                await self._purged()
            await anyio.sleep(seconds)

    async def _purged(self) -> None:
        try:
            await self.store.purge(oldest_kept(self.now(), self.days))
        except OSError as error:
            logger.warning("the old conversations could not be deleted from the history: %s", error.strerror)

    async def conversations(self) -> tuple[Conversation, ...]:
        return await self.store.conversations()

    def live(self) -> AbstractAsyncContextManager[AsyncIterator[str]]:
        return self._following(from_the_start=False)

    def current(self) -> AbstractAsyncContextManager[AsyncIterator[str]]:
        return self._following(from_the_start=True)

    async def earlier(self, conversation: str) -> tuple[str, ...]:
        return await self.store.read(conversation)

    @asynccontextmanager
    async def _following(self, *, from_the_start: bool) -> AsyncGenerator[AsyncIterator[str]]:
        told, heard = anyio.create_memory_object_stream[str](self.most_behind)
        async with told, heard:
            async with self._lock:
                past = await self._past() if from_the_start else ()
                self._followers.append(told)
            try:
                async with aclosing(_chained(past, heard)) as lines:
                    yield lines
            finally:
                if told in self._followers:
                    self._followers.remove(told)

    async def _past(self) -> tuple[str, ...]:
        return () if self._current is None else await self.store.read(self._current)
