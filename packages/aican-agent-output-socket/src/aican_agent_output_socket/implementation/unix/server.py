import asyncio
import errno
import json
import logging
import math
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, assert_never, cast, override

import anyio
from aican_agent_output.ports import AgentOutput

from aican_agent_output_socket.domain.requests import (
    Ignored,
    Listed,
    Loaded,
    Refused,
    listing,
    loaded,
    refusal,
    request_of,
    unknown,
    unreadable,
)

if TYPE_CHECKING:
    from asyncio import StreamReader, StreamWriter
    from collections.abc import AsyncIterable, Callable
    from pathlib import Path

    from aican_agent_output.ports import Feed
    from anyio.streams.memory import MemoryObjectSendStream

PRIVATE_DIRECTORY: Final = 0o700
PRIVATE_SOCKET: Final = 0o600
LONGEST_REQUEST: Final = 65_536

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Client:
    reader: StreamReader
    writer: StreamWriter
    feed: Feed
    sending: anyio.Lock = field(default_factory=anyio.Lock)

    async def _send(self, line: str) -> None:
        async with self.sending:
            self.writer.write(f"{line}\n".encode())
            await self.writer.drain()

    async def told(self) -> None:
        async with self.feed.current() as lines:
            async for line in lines:
                await self._send(line)

    async def asked(self) -> None:
        while line := await self._asked_next():
            await self._answered(line)

    async def _asked_next(self) -> bytes | None:
        try:
            return await self.reader.readuntil(b"\n")
        except asyncio.IncompleteReadError:
            return None

    async def _answered(self, line: bytes) -> None:
        try:
            request = request_of(cast("object", json.loads(line)))
        except ValueError, RecursionError:
            request = unreadable()
        match request:
            case Listed(id=id_):
                await self._send(listing(id_, await self.feed.conversations()))
            case Loaded():
                await self._replayed(request)
            case Refused():
                await self._send(refusal(request))
            case Ignored():
                return
            case _:
                assert_never(request)

    async def _replayed(self, request: Loaded) -> None:
        if request.conversation not in {each.name for each in await self.feed.conversations()}:
            await self._send(refusal(unknown(request)))
            return
        for line in await self.feed.earlier(request.conversation):
            await self._send(line)
        await self._send(loaded(request.id))

    async def served(self) -> None:
        logger.info("a program follows the agent's output")
        try:
            async with anyio.create_task_group() as tasks:
                _ = tasks.start_soon(self.asked)
                await self.told()
                tasks.cancel_scope.cancel()
        except* OSError, asyncio.LimitOverrunError:
            logger.debug("the program that followed the agent's output was cut off")
        finally:
            self.writer.transport.abort()
        logger.info("a program no longer follows the agent's output")


def welcoming(arriving: MemoryObjectSendStream[Client], feed: Feed) -> Callable[[StreamReader, StreamWriter], None]:
    def welcome(reader: StreamReader, writer: StreamWriter) -> None:
        try:
            arriving.send_nowait(Client(reader=reader, writer=writer, feed=feed))
        except anyio.ClosedResourceError:
            writer.transport.abort()

    return welcome


async def _answers(path: Path) -> bool:
    try:
        _, writer = await asyncio.open_unix_connection(path)
    except OSError:
        return False
    writer.transport.abort()
    return True


def _occupied(path: Path) -> OSError:
    return OSError(errno.EADDRINUSE, os.strerror(errno.EADDRINUSE), str(path))


async def _private(directory: Path) -> None:
    await anyio.Path(directory).mkdir(mode=PRIVATE_DIRECTORY, parents=True, exist_ok=True)


async def _served(arrived: AsyncIterable[Client]) -> None:
    async with anyio.create_task_group() as tasks:
        async for client in arrived:
            _ = tasks.start_soon(client.served)


@dataclass(frozen=True, slots=True)
class SocketServer(AgentOutput):
    path: Path

    @override
    async def follow(self, feed: Feed, /) -> None:
        await _private(self.path.parent)
        if await _answers(self.path):
            raise _occupied(self.path)
        arriving, arrived = anyio.create_memory_object_stream[Client](math.inf)
        async with arriving, arrived:
            server = await asyncio.start_unix_server(
                welcoming(arriving, feed), self.path, limit=LONGEST_REQUEST, start_serving=False
            )
            try:
                await anyio.Path(self.path).chmod(PRIVATE_SOCKET)
                await server.start_serving()
                logger.info("the agent's output is streamed on %s", self.path)
                await _served(arrived)
            finally:
                server.close()
                server.abort_clients()
