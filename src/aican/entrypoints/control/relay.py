import logging
import os
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, cast

import anyio
from anyio import BrokenResourceError, ClosedResourceError

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterable
    from pathlib import Path
    from typing import BinaryIO

    from anyio.abc import ByteReceiveStream, ByteSendStream, SocketStream

type Launch = tuple[str, tuple[str, ...]]

CHUNK: Final = 1 << 16
OWNER_ONLY: Final = 0o700
OWNER_READS_AND_WRITES: Final = 0o600

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Relay:
    socket: Path
    launch: Launch


async def sent_on(chunks: AsyncIterable[bytes], sink: ByteSendStream) -> None:
    try:
        async for chunk in chunks:
            await sink.send(chunk)
    except BrokenResourceError, ClosedResourceError:
        logger.info("a tool served through the bridge was left before it had answered")


async def _asked(stream: SocketStream, sink: ByteSendStream) -> None:
    await sent_on(stream, sink)
    await sink.aclose()


async def _connected(launch: Launch, stream: SocketStream) -> None:
    command, args = launch
    async with stream:
        try:
            process = await anyio.open_process((command, *args), stderr=None)
        except OSError as error:
            logger.warning("a tool cannot be served through the bridge: %s", error)
            return
        async with process, anyio.create_task_group() as tasks:
            _ = tasks.start_soon(_asked, stream, cast("ByteSendStream", process.stdin))
            await sent_on(cast("ByteReceiveStream", process.stdout), stream)
            tasks.cancel_scope.cancel()


def _remove(relays: tuple[Relay, ...]) -> None:
    for relay in relays:
        relay.socket.unlink(missing_ok=True)


@asynccontextmanager
async def relaying(relays: tuple[Relay, ...]) -> AsyncGenerator[None]:
    async with AsyncExitStack() as listeners, anyio.create_task_group() as tasks:
        for relay in relays:
            await anyio.Path(relay.socket.parent).mkdir(mode=OWNER_ONLY, parents=True, exist_ok=True)
            listener = await listeners.enter_async_context(
                await anyio.create_unix_listener(relay.socket, mode=OWNER_READS_AND_WRITES)
            )
            _ = tasks.start_soon(listener.serve, partial(_connected, relay.launch))
        try:
            yield
        finally:
            tasks.cancel_scope.cancel()
            _remove(relays)


async def _read_from(incoming: int, stream: SocketStream) -> None:
    await anyio.wait_readable(incoming)
    while chunk := os.read(incoming, CHUNK):
        await stream.send(chunk)
        await anyio.wait_readable(incoming)
    await stream.send_eof()


def _written(outgoing: BinaryIO, chunk: bytes) -> None:
    _ = outgoing.write(chunk)
    outgoing.flush()


async def through(socket: Path, incoming: int, outgoing: BinaryIO) -> None:
    async with await anyio.connect_unix(socket) as stream, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(_read_from, incoming, stream)
        async for chunk in stream:
            await anyio.to_thread.run_sync(_written, outgoing, chunk)
        tasks.cancel_scope.cancel()
