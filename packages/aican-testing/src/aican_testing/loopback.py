from array import array
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import replace
from itertools import cycle
from typing import TYPE_CHECKING, ClassVar, Final, cast

import anyio
from aican_kernel.problems import Category, Problem
from aican_transport.audio import RATE, WIDTH
from aican_transport.capabilities import NO_CAPABILITIES, Capabilities
from aican_transport.received import Frame, Overrun, Received, Speaker, SpeakerJoined, SpeakerLeft, Written
from aican_transport.settings import DEFAULT_REFERENCE_DELAY, LISTENED, REFERENCE_DELAY
from pydantic import BaseModel, ConfigDict, Field, ValidationError

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section
    from aican_transport.ports import Outgoing, Transport
    from anyio.abc import TaskGroup, TaskStatus

LOOPBACK: Final = Speaker(id="loopback", name="Loopback")
_LOWEST: Final = -(2**15)
_HIGHEST: Final = 2**15 - 1


class LoopbackSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    delay: float = Field(
        default=0.0,
        ge=0,
        description=(
            "Seconds between the moment a sound is pulled and the moment it leaves the speaker, "
            "and so comes back as input."
        ),
    )
    gain: float = Field(
        default=1.0,
        ge=0,
        description="Factor applied to the sound on its way back: 0 brings back silence, 1 the sound unchanged.",
    )
    block: int = Field(
        default=20,
        gt=0,
        multiple_of=10,
        description="Duration of each frame pulled and received, in milliseconds, a whole multiple of 10.",
    )
    queue: int = Field(
        default=50,
        ge=1,
        description="Frames held for the bridge; beyond, the oldest is dropped and an Overrun counts it.",
    )
    real_time: bool = Field(
        default=True,
        description=(
            "Whether the loopback waits for the duration of each frame, as a device does; "
            "off, it runs as fast as the event loop lets it."
        ),
    )

    listened: frozenset[str] = Field(default=frozenset(), strict=False, description=LISTENED)
    reference_delay: float = Field(default=DEFAULT_REFERENCE_DELAY, ge=0, strict=False, description=REFERENCE_DELAY)
    visits: tuple[float, ...] = Field(
        default=(),
        strict=False,
        description=(
            "Seconds after which the speaker of the loopback arrives, then leaves, then arrives again, and so on, "
            "each counted from the one before; empty, the loopback tells no presence."
        ),
    )


class _Inbox:
    def __init__(self, bound: int) -> None:
        self._frames: deque[Frame] = deque()
        self._bound: int = bound
        self._dropped: int = 0
        self._told: deque[Received] = deque()
        self._arrived: anyio.Event = anyio.Event()

    def put(self, frame: Frame) -> None:
        if len(self._frames) == self._bound:
            self._dropped += len(self._frames.popleft().pcm) // WIDTH
        self._frames.append(frame)
        self._arrived.set()

    def tell(self, word: Received) -> None:
        self._told.append(word)
        self._arrived.set()

    async def next(self) -> Received:
        while not self._frames and not self._told:
            self._arrived = anyio.Event()
            await self._arrived.wait()
        if self._told:
            return self._told.popleft()
        if self._dropped:
            dropped, self._dropped = self._dropped, 0
            return Overrun(dropped=dropped)
        return self._frames.popleft()


def _gained(pcm: bytes, gain: float) -> bytes:
    samples = array("h", pcm)
    return array("h", (min(max(round(sample * gain), _LOWEST), _HIGHEST) for sample in samples)).tobytes()


class Loopback:
    def __init__(self, *, settings: LoopbackSettings, clock: Callable[[], float], tasks: TaskGroup) -> None:
        self._settings: LoopbackSettings = settings
        self._clock: Callable[[], float] = clock
        self._tasks: TaskGroup = tasks
        self._ahead: bytearray = bytearray()
        self._inbox: _Inbox | None = None

    @property
    def capabilities(self) -> Capabilities:
        return replace(
            NO_CAPABILITIES,
            exact_timing=True,
            overlaps=True,
            tells_presence=bool(self._settings.visits),
            carries_text=True,
        )

    async def carry(self, outgoing: Outgoing, /) -> AsyncGenerator[Received]:
        inbox = _Inbox(self._settings.queue)
        scope = cast("anyio.CancelScope", await self._tasks.start(self._device, outgoing, inbox))
        visits = cast("anyio.CancelScope", await self._tasks.start(self._visits, inbox))
        self._inbox = inbox
        try:
            while True:
                yield await inbox.next()
        finally:
            self._inbox = None
            scope.cancel()
            visits.cancel()

    async def write(self, text: str, /) -> bool:
        if self._inbox is None:
            return False
        self._inbox.tell(Written(speaker=LOOPBACK, text=text))
        return True

    def discard(self) -> None:
        self._ahead[:] = bytes(len(self._ahead))

    async def _visits(self, inbox: _Inbox, *, task_status: TaskStatus[anyio.CancelScope]) -> None:
        with anyio.CancelScope() as scope:
            task_status.started(scope)
            for after, word in zip(
                self._settings.visits,
                cycle((SpeakerJoined(speaker=LOOPBACK), SpeakerLeft(speaker=LOOPBACK))),
                strict=False,
            ):
                await anyio.sleep(after)
                inbox.tell(word)

    async def _device(self, outgoing: Outgoing, inbox: _Inbox, *, task_status: TaskStatus[anyio.CancelScope]) -> None:
        latency = round(self._settings.delay * RATE)
        size = self._settings.block * RATE // 1000 * WIDTH
        pause = self._settings.block / 1000 if self._settings.real_time else 0
        self._ahead = bytearray(latency * WIDTH)
        origin = self._clock()
        position = 0
        with anyio.CancelScope() as scope:
            task_status.started(scope)
            while True:
                pulled = outgoing(size, origin + (position + latency) / RATE).ljust(size, b"\0")
                self._ahead += _gained(pulled, self._settings.gain)
                pcm = bytes(self._ahead[:size])
                del self._ahead[:size]
                inbox.put(Frame(pcm=pcm, at=origin + position / RATE, position=position, speaker=LOOPBACK))
                position += size // WIDTH
                await anyio.sleep(pause)


class LoopbackTransportAdapter:
    @property
    def schema(self) -> Schema:
        return LoopbackSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = LoopbackSettings.model_validate(dict(section))
        except ValidationError as error:
            return [
                Problem(
                    category=Category.COULD_NOT_START,
                    message=f"{'.'.join(str(part) for part in detail['loc'])}: {detail['msg']}",
                    detail=detail["type"],
                )
                for detail in error.errors()
            ]
        return []

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Transport]:
        settings = LoopbackSettings.model_validate(dict(section))
        async with anyio.create_task_group() as tasks:
            yield Loopback(settings=settings, clock=context.clock, tasks=tasks)
            tasks.cancel_scope.cancel()
