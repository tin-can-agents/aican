import asyncio
import logging
import re
from collections import deque
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, Protocol, cast, override

import anyio
import cffi
import jack
from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem
from aican_transport.audio import BLOCK, RATE, WIDTH
from aican_transport.capabilities import Capabilities

from aican_transport_pipewire.client_configuration import SHIPPED, private_configuration
from aican_transport_pipewire.defaults import changed_defaults
from aican_transport_pipewire.guarded import Guarded
from aican_transport_pipewire.library import LIBRARY
from aican_transport_pipewire.streams import SAMPLE, Capture, Inbox, Playback, Position, to_floats, to_pcm

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context
    from aican_transport.ports import Outgoing, Transport
    from aican_transport.received import Received
    from anyio.abc import TaskGroup, TaskStatus

    from aican_transport_pipewire.settings import PipeWireSettings

logger = logging.getLogger(__name__)

CLIENT: Final = "aican"
_IDLE_PERIODS: Final = 4
_LATENCY: Final = """
typedef struct { uint32_t min; uint32_t max; } latency_range;
void jack_port_get_latency_range(void *port, int mode, latency_range *range);
"""
_DEFAULT: Final = "system"
_SPECIAL: Final = re.compile(r"([.\[\]()*+?{}|^$\\])")
_CAPTURE_MODE: Final = 0
_PLAYBACK_MODE: Final = 1
_WRAP: Final = 2**32


class DeviceError(Exception):
    pass


class Client(jack.Client):
    abandoned: bool = False

    @override
    def close(self, ignore_errors: bool = True) -> None:
        if not self.abandoned:
            super().close(ignore_errors)


@dataclass(frozen=True, slots=True, kw_only=True)
class Cycle:
    captured: bytes
    frame: int
    missed: int


class _Range(Protocol):
    max: int


class _Library(Protocol):
    def jack_port_get_latency_range(self, port: object, mode: int, found: object, /) -> None: ...


class Latencies:
    def __init__(self) -> None:
        self._ffi: cffi.FFI = cffi.FFI()
        self._ffi.cdef(_LATENCY)
        self._library: _Library = cast("_Library", self._ffi.dlopen(LIBRARY))

    def of(self, port: jack.Port, mode: int) -> int:
        held: dict[str, int] = vars(port)
        pointer = self._ffi.cast("void *", held["_ptr"])
        found = self._ffi.new("latency_range *")
        self._library.jack_port_get_latency_range(pointer, mode, found)
        return cast("_Range", found).max


class Session:
    def __init__(self, queue: int) -> None:
        self.cycles: deque[Cycle] = deque()
        self.woken: anyio.Event = anyio.Event()
        self.capture: Capture = Capture()
        self.inbox: Inbox = Inbox(queue)
        self.arrived: anyio.Event = anyio.Event()
        self.position: Position = Position()
        self.filled: bool = False

    def hand(self, cycle: Cycle) -> None:
        self.cycles.append(cycle)
        self.woken.set()


class Device:
    def __init__(self, *, client: Client, settings: PipeWireSettings, context: Context, tasks: TaskGroup) -> None:
        self._client: Client = client
        self._settings: PipeWireSettings = settings
        self._context: Context = context
        self._tasks: TaskGroup = tasks
        self._loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
        self._input: jack.OwnPort = client.inports.register("input")
        self._output: jack.OwnPort = client.outports.register("output")
        self._latencies: Latencies = Latencies()
        self._playback: Playback = Playback()
        self._session: Session | None = None
        self._changed: anyio.Event = anyio.Event()
        self._stopped: str | None = None
        self._found: dict[str, bool] = {}
        self._cycles: int = 0

    @property
    def capabilities(self) -> Capabilities:
        return Capabilities(cancels_echo=False, exact_timing=False, several_speakers=False, overlaps=True)

    def discard(self) -> None:
        self._playback.discard()
        if self._session is not None:
            self._session.filled = False

    async def stop(self) -> None:
        if self._client.abandoned:
            return
        self._session = None
        for port in (self._input, self._output):
            with suppress(jack.JackError):
                port.disconnect()
        with anyio.CancelScope(shield=True):
            await self._idle()
        self._client.deactivate()

    async def _idle(self) -> None:
        seen = -1
        while seen != self._cycles:
            seen = self._cycles
            await anyio.sleep(_IDLE_PERIODS * self._client.blocksize / RATE)

    async def start(self) -> None:
        self._client.set_process_callback(Guarded(self._process, partial(self._loop.call_soon_threadsafe, self._stop)))
        self._client.set_port_registration_callback(self._registered)
        self._client.set_shutdown_callback(self._shutdown)
        self._client.activate()
        await self._connect()
        _ = self._tasks.start_soon(self._watch)
        if self._settings.capture is None or self._settings.playback is None:
            _ = self._tasks.start_soon(self._follow)

    def _process(self, frames: int) -> None:
        self._cycles += 1
        session = self._session
        taken = b"" if session is None else self._playback.take(frames)
        self._output.get_buffer()[:] = taken.ljust(frames * SAMPLE, b"\0")
        if session is None:
            return
        cycle = Cycle(
            captured=bytes(self._input.get_buffer()),
            frame=self._client.last_frame_time,
            missed=frames - len(taken) // SAMPLE,
        )
        _ = self._loop.call_soon_threadsafe(session.hand, cycle)

    def _registered(self, *_changed: object) -> None:
        _ = self._loop.call_soon_threadsafe(self._wake)

    def _shutdown(self, _status: jack.Status, reason: str) -> None:
        self._client.abandoned = True
        _ = self._loop.call_soon_threadsafe(self._stop, reason)

    def _wake(self) -> None:
        self._changed.set()

    def _stop(self, reason: str) -> None:
        self._stopped = reason
        self._changed.set()
        if self._session is not None:
            self._session.woken.set()

    async def _watch(self) -> None:
        while self._stopped is None:
            await self._changed.wait()
            self._changed = anyio.Event()
            if self._stopped is None:
                await self._connect()
        await self._fail(Category.STOPPED_WHILE_RUNNING, "PipeWire stopped", self._stopped)

    async def _fail(self, category: Category, message: str, detail: str) -> None:
        problem = Problem(category=category, message=message, detail=detail)
        logger.warning("%s: %s", message, detail)
        await self._context.publish(Failed(brick=self._context.brick, problem=problem))

    def _ports_of(self, node: str | None, *, source: bool) -> list[jack.Port]:
        name = _DEFAULT if node is None else _SPECIAL.sub(r"\\\1", node)
        ports = self._client.get_ports(name_pattern=f"^{name}:", is_audio=True, is_output=source, is_input=not source)
        if node is not None:
            return ports
        kind = "capture" if source else "playback"
        return [port for port in ports if port.name.startswith(f"{_DEFAULT}:{kind}_")]

    async def _follow(self) -> None:
        unnamed = {"capture": self._settings.capture, "playback": self._settings.playback}
        ports = {"capture": self._input, "playback": self._output}
        async for direction in changed_defaults():
            if unnamed[direction] is None:
                with suppress(jack.JackError):
                    ports[direction].disconnect()
                await self._connect()
        await self._fail(Category.RECOVERING, "the default devices are no longer followed", "pw-metadata ended")

    def _link(self, source: str, destination: str) -> None:
        with suppress(jack.JackError):
            self._client.connect(source, destination)

    async def _connect(self) -> None:
        sources = self._ports_of(self._settings.capture, source=True)[:1]
        sinks = self._ports_of(self._settings.playback, source=False)
        for port in sources:
            self._link(port.name, self._input.name)
        for port in sinks:
            self._link(self._output.name, port.name)
        await self._tell("capture", self._settings.capture, found=bool(sources))
        await self._tell("playback", self._settings.playback, found=bool(sinks))

    async def _tell(self, direction: str, node: str | None, *, found: bool) -> None:
        before = self._found.get(direction, True)
        self._found[direction] = found
        if before and not found:
            await self._fail(
                Category.RECOVERING,
                f"the {direction} device is missing",
                "no default device" if node is None else f"no node named {node}",
            )
        elif found and not before and all(self._found.values()):
            await self._context.publish(Ready(brick=self._context.brick))

    async def carry(self, outgoing: Outgoing, /) -> AsyncGenerator[Received]:
        session = Session(self._settings.queue)
        scope = cast("anyio.CancelScope", await self._tasks.start(self._pump, outgoing, session))
        try:
            while True:
                received = session.inbox.take()
                if received is not None:
                    yield received
                    continue
                if self._stopped is not None:
                    message = f"PipeWire stopped: {self._stopped}"
                    raise DeviceError(message)
                await session.arrived.wait()
                session.arrived = anyio.Event()
        finally:
            scope.cancel()
            self._session = None
            self._playback.discard()

    async def _pump(self, outgoing: Outgoing, session: Session, *, task_status: TaskStatus[anyio.CancelScope]) -> None:
        with anyio.CancelScope() as scope:
            task_status.started(scope)
            self._session = session
            while self._stopped is None:
                await session.woken.wait()
                session.woken = anyio.Event()
                self._exchange(outgoing, session)
                session.arrived.set()
            session.arrived.set()

    def _exchange(self, outgoing: Outgoing, session: Session) -> None:
        latest: Cycle | None = None
        while session.cycles:
            latest = session.cycles.popleft()
            self._receive(latest, session)
        if latest is not None:
            self._refill(outgoing, session, latest)

    def _start_of(self, cycle: Cycle) -> float:
        return self._context.clock() - (self._client.frame_time - cycle.frame) % _WRAP / RATE

    def _receive(self, cycle: Cycle, session: Session) -> None:
        if session.filled and cycle.missed:
            session.inbox.miss(cycle.missed)
        frame = session.capture.frame(
            to_pcm(cycle.captured),
            position=session.position.of(cycle.frame, len(cycle.captured) // SAMPLE),
            at=self._start_of(cycle) - self._latencies.of(self._input, _CAPTURE_MODE) / RATE,
            rate=RATE,
        )
        if frame is not None:
            session.inbox.put(frame)

    def _refill(self, outgoing: Outgoing, session: Session, cycle: Cycle) -> None:
        period = len(cycle.captured) // SAMPLE
        level = self._playback.level
        wanted = period + self._settings.buffer * RATE // 1000 - level
        if wanted <= 0:
            return
        samples = -(-wanted // BLOCK) * BLOCK
        delay = period + level + self._latencies.of(self._output, _PLAYBACK_MODE)
        pulled = outgoing(samples * WIDTH, self._start_of(cycle) + delay / RATE).ljust(samples * WIDTH, b"\0")
        self._playback.put(to_floats(pulled))
        session.filled = True


@asynccontextmanager
async def opened_device(settings: PipeWireSettings, context: Context) -> AsyncGenerator[Transport]:
    try:
        with private_configuration(SHIPPED):
            client = Client(CLIENT, no_start_server=True)
    except (jack.JackOpenError, OSError) as error:
        problem = Problem(category=Category.COULD_NOT_START, message="PipeWire cannot be reached", detail=str(error))
        await context.publish(Failed(brick=context.brick, problem=problem))
        raise DeviceError(problem.message) from error
    try:
        if client.samplerate != RATE:
            problem = Problem(
                category=Category.COULD_NOT_START,
                message=f"PipeWire's graph must run at {RATE} Hz",
                detail=f"it runs at {client.samplerate} Hz",
            )
            await context.publish(Failed(brick=context.brick, problem=problem))
            raise DeviceError(problem.message)
        async with anyio.create_task_group() as tasks:
            device = Device(client=client, settings=settings, context=context, tasks=tasks)
            await device.start()
            try:
                yield device
            finally:
                tasks.cancel_scope.cancel()
                await device.stop()
    finally:
        client.close()
