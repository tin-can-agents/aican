import logging
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager, aclosing
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Final, Protocol, assert_never

import anyio
import stamina
from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem
from aican_transport.audio import BLOCK_BYTES, RATE, WIDTH
from aican_transport.capabilities import NO_CAPABILITIES, Capabilities
from aican_transport.received import Frame

from aican_transport_livekit.domain.call import (
    NOT_YET_CALLED,
    Call,
    Deliver,
    Listen,
    Refuse,
    SayFailed,
    SayReady,
    Subscribe,
    Track,
    lost,
    may_hear,
    may_send,
    step,
)
from aican_transport_livekit.implementation.rtc.inbox import QUEUE, Inbox

if TYPE_CHECKING:
    from aican_kernel.adapter import Publish
    from aican_transport.ports import Outgoing
    from aican_transport.received import Received
    from anyio.abc import TaskGroup

    from aican_transport_livekit.domain.call import Command, Event, Word

logger = logging.getLogger(__name__)

LONGEST_WAIT_BEFORE_RECONNECTING: Final = 30.0
DISCONNECTED: Final = "disconnected from the LiveKit room, reconnecting"
ENDED: Final = "the call ended"
SENT_AT_ONCE: Final = 2 * BLOCK_BYTES


class CallLostError(Exception):
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Ticket:
    url: str
    token: str = field(repr=False)
    key: bytes = field(repr=False)
    attributes: Mapping[str, str] = field(repr=False)


class Room(Protocol):
    @property
    def queued(self) -> float: ...
    def events(self) -> AsyncIterator[Event]: ...
    def subscribe(self, track_id: str, /) -> None: ...
    def heard(self, track_id: str, /) -> AsyncGenerator[bytes]: ...
    async def send(self, pcm: bytes, /) -> None: ...
    def clear(self) -> None: ...


type Connecting = Callable[[Ticket], AbstractAsyncContextManager[Room]]


@dataclass(slots=True, kw_only=True)
class LiveKit:
    connecting: Connecting
    tickets: Callable[[], Awaitable[Ticket]]
    clock: Callable[[], float]
    publish: Publish
    brick: str
    call: Call = NOT_YET_CALLED
    room: Room | None = None
    carrying: Outgoing | None = None
    inbox: Inbox | None = None
    samples: int = 0
    changed: anyio.Event = field(default_factory=anyio.Event)

    @property
    def capabilities(self) -> Capabilities:
        return replace(NO_CAPABILITIES, several_speakers=True, tells_presence=True)

    async def run(self) -> None:
        async for attempt in stamina.retry_context(
            on=CallLostError, attempts=None, timeout=None, wait_max=LONGEST_WAIT_BEFORE_RECONNECTING
        ):
            with attempt:
                await self._call()

    async def _call(self) -> None:
        try:
            async with self.connecting(await self.tickets()) as room, anyio.create_task_group() as tasks:
                self.room = room
                _ = tasks.start_soon(self._send, room)
                async for event in room.events():
                    await self._follow(event, room, tasks)
                tasks.cancel_scope.cancel()
        except CallLostError as error:
            await self._lose(str(error))
            raise
        finally:
            self.room = None
        await self._lose(ENDED)
        raise CallLostError(ENDED)

    async def _follow(self, event: Event, room: Room, tasks: TaskGroup) -> None:
        self.call, commands = step(self.call, event)
        self.changed.set()
        for command in commands:
            await self._carry_out(command, room, tasks)
        if not may_send(self.call):
            room.clear()

    async def _carry_out(self, command: Command, room: Room, tasks: TaskGroup) -> None:
        match command:
            case Subscribe(track=track):
                room.subscribe(track.id)
            case Listen(track=track):
                _ = tasks.start_soon(self._hear, room, track)
            case _:
                await self._tell(command)

    async def _lose(self, reason: str) -> None:
        self.call, words = lost(self.call, reason)
        for word in words:
            await self._tell(word)

    async def _tell(self, word: Word) -> None:
        match word:
            case SayReady():
                logger.info("in the LiveKit room")
                await self.publish(Ready(brick=self.brick))
            case SayFailed(reason=reason):
                logger.warning("%s: %s", DISCONNECTED, reason)
                problem = Problem(category=Category.RECOVERING, message=DISCONNECTED, detail=reason)
                await self.publish(Failed(brick=self.brick, problem=problem))
            case Deliver(item=item):
                self._deliver(item)
            case Refuse(speaker=speaker, reason=reason):
                logger.warning("refused to hear %r, identity %s: %s", speaker.name, speaker.id, reason)
            case _:
                assert_never(word)

    def _deliver(self, item: Received) -> None:
        if self.inbox is not None:
            self.inbox.put(item)

    async def _hear(self, room: Room, track: Track) -> None:
        async with aclosing(room.heard(track.id)) as heard:
            async for pcm in heard:
                if may_hear(self.call, track.speaker):
                    self._deliver(self._frame(pcm, track))

    def _frame(self, pcm: bytes, track: Track) -> Frame:
        samples = len(pcm) // WIDTH
        position, self.samples = self.samples, self.samples + samples
        return Frame(pcm=pcm, at=self.clock() - samples / RATE, position=position, speaker=track.speaker)

    async def _send(self, room: Room) -> None:
        while True:
            outgoing = await self._outgoing()
            await room.send(outgoing(SENT_AT_ONCE, self.clock() + room.queued).ljust(SENT_AT_ONCE, b"\0"))

    async def _outgoing(self) -> Outgoing:
        while self.carrying is None or not may_send(self.call):
            self.changed = anyio.Event()
            await self.changed.wait()
        return self.carrying

    async def carry(self, outgoing: Outgoing, /) -> AsyncGenerator[Received]:
        inbox = Inbox(QUEUE)
        self.carrying, self.inbox = outgoing, inbox
        self.changed.set()
        try:
            while True:
                yield await inbox.next()
        finally:
            self.carrying, self.inbox = None, None
            self.discard()

    async def write(self, _text: str, /) -> bool:
        return False

    def discard(self) -> None:
        if self.room is not None:
            self.room.clear()
