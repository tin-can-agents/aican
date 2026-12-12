import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.events import Failed, Ready, Starting, Stopped
from aican_kernel.problems import Category, Problem

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterable, Awaitable, Callable
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Publish
    from aican_kernel.bus import Bus
    from aican_kernel.events import Event
    from anyio.abc import TaskGroup, TaskStatus

    from aican.configuration.settings import Settings

logger = logging.getLogger(__name__)
LAST_WORD: Final = 1.0


async def unheard(_event: Event, /) -> None:
    return None


def _failed(brick: str, error: Exception, *, entered: bool) -> Failed:
    category, verb = (
        (Category.STOPPED_WHILE_RUNNING, "stopped while running")
        if entered
        else (Category.COULD_NOT_START, "could not start")
    )
    return Failed(
        brick=brick,
        problem=Problem(category=category, message=f"{brick} {verb}", detail=f"{type(error).__name__}: {error}"),
    )


@asynccontextmanager
async def announced[P](brick: str, opening: AbstractAsyncContextManager[P], publish: Publish) -> AsyncGenerator[P]:
    await publish(Starting(brick=brick))
    try:
        async with opening as port:
            yield port
    finally:
        with anyio.move_on_after(LAST_WORD, shield=True):
            await publish(Stopped(brick=brick))


@asynccontextmanager
async def _judged[P](brick: str, opening: AbstractAsyncContextManager[P], publish: Publish) -> AsyncGenerator[P]:
    entered = False
    try:
        async with opening as port:
            entered = True
            await publish(Ready(brick=brick))
            yield port
    except Exception as error:
        with anyio.move_on_after(LAST_WORD, shield=True):
            await publish(_failed(brick, error, entered=entered))
        raise


def published[P](
    brick: str, opening: AbstractAsyncContextManager[P], publish: Publish
) -> AbstractAsyncContextManager[P]:
    return announced(brick, _judged(brick, opening, publish), publish)


@dataclass(frozen=True, slots=True, kw_only=True)
class Draining:
    port: str
    after: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Cut:
    port: str


class _Tenure[P]:
    def __init__(self, port: P, left: anyio.Event) -> None:
        self.port: P = port
        self.left: anyio.Event = left
        self.holds: int = 0
        self.calls: set[anyio.CancelScope] = set()
        self.replaced: anyio.Event = anyio.Event()
        self._changed: anyio.Event = anyio.Event()

    def changed(self) -> None:
        changed, self._changed = self._changed, anyio.Event()
        changed.set()

    def released(self) -> None:
        self.holds -= 1
        self.changed()

    async def until(self, done: Callable[[], bool]) -> None:
        while not done():
            await self._changed.wait()

    def cut(self, draining: Draining) -> None:
        if self.calls:
            logger.warning(
                "the %s replaced by a reload still ran %d calls after %s s: they are cut and it is closed",
                draining.port,
                len(self.calls),
                draining.after,
            )
        for call in self.calls:
            call.cancel()


async def _held[P](opening: AbstractAsyncContextManager[P], left: anyio.Event, *, task_status: TaskStatus[P]) -> None:
    async with opening as port:
        task_status.started(port)
        await left.wait()


type Retirement = Callable[[], None]


def _retire_all(retirements: tuple[Retirement, ...]) -> None:
    for retirement in retirements:
        retirement()


class Retirements:
    def __init__(self) -> None:
        self._kept: list[Retirement] = []

    def keep(self, retirement: Retirement) -> None:
        self._kept.append(retirement)

    def due(self) -> Retirement:
        due, self._kept = tuple(self._kept), []
        return partial(_retire_all, due)

    def held[P](self, switch: Switched[P]) -> P:
        tenure = switch.held()
        self.keep(tenure.released)
        return tenure.port


class Standby[P]:
    def __init__(self, tenure: _Tenure[P], switched: Switched[P]) -> None:
        self.port: P = tenure.port
        self._tenure: _Tenure[P] = tenure
        self._switched: Switched[P] = switched

    def hand_over(self) -> None:
        self._switched.hand_over(self._tenure)

    def drop(self) -> None:
        self._switched.drain(self._tenure)


class Switched[P]:
    def __init__(self, tenure: _Tenure[P], draining: Draining, tasks: TaskGroup, drains: TaskGroup) -> None:
        self._tenure: _Tenure[P] = tenure
        self._draining: Draining = draining
        self._tasks: TaskGroup = tasks
        self._drains: TaskGroup = drains
        self._open: set[_Tenure[P]] = {tenure}

    @property
    def current(self) -> P:
        return self._tenure.port

    async def standby(self, opening: AbstractAsyncContextManager[P]) -> Standby[P]:
        left = anyio.Event()
        tenure = _Tenure(cast("P", await self._tasks.start(_held, opening, left)), left)
        self._open.add(tenure)
        return Standby(tenure, self)

    def hand_over(self, tenure: _Tenure[P]) -> None:
        replaced, self._tenure = self._tenure, tenure
        replaced.replaced.set()
        self.drain(replaced)

    def drain(self, tenure: _Tenure[P]) -> None:
        _ = self._drains.start_soon(self._drained, tenure)

    async def _drained(self, tenure: _Tenure[P]) -> None:
        await tenure.until(lambda: tenure.holds == 0)
        with anyio.move_on_after(self._draining.after):
            await tenure.until(lambda: not tenure.calls)
        tenure.cut(self._draining)
        tenure.left.set()
        self._open.discard(tenure)

    async def switch(self, opening: AbstractAsyncContextManager[P]) -> None:
        (await self.standby(opening)).hand_over()

    def held(self) -> _Tenure[P]:
        tenure = self._tenure
        tenure.holds += 1
        return tenure

    async def call[R](self, operation: Callable[[P], Awaitable[R]]) -> R | Cut:
        tenure = self._tenure
        with anyio.CancelScope() as call:
            tenure.calls.add(call)
            try:
                return await operation(tenure.port)
            finally:
                tenure.calls.discard(call)
                tenure.changed()
        return Cut(port=self._draining.port)

    def retire(self) -> None:
        self._drains.cancel_scope.cancel()
        for tenure in self._open:
            tenure.left.set()


@asynccontextmanager
async def switched[P](opening: AbstractAsyncContextManager[P], draining: Draining) -> AsyncGenerator[Switched[P]]:
    async with anyio.create_task_group() as tasks, anyio.create_task_group() as drains:
        left = anyio.Event()
        switch = Switched(_Tenure(cast("P", await tasks.start(_held, opening, left)), left), draining, tasks, drains)
        try:
            yield switch
        finally:
            switch.retire()


class Watch:
    def __init__(self) -> None:
        self.ready: bool | None = None
        self.given_up: bool = False
        self._changed: anyio.Event = anyio.Event()

    def record(self, *, ready: bool, given_up: bool = False) -> None:
        self.ready = ready
        self.given_up = not ready and (self.given_up or given_up)
        changed, self._changed = self._changed, anyio.Event()
        changed.set()

    async def settled(self) -> bool:
        while self.ready is None:
            await self._changed.wait()
        return self.ready

    async def until_lost(self) -> None:
        while self.ready is not False:
            await self._changed.wait()

    async def until_ready(self) -> None:
        while self.ready is not True:
            await self._changed.wait()

    async def until_ready_or_given_up(self) -> bool:
        while self.ready is not True and not self.given_up:
            await self._changed.wait()
        return self.ready is True

    async def is_ready(self) -> bool:
        return self.ready is True


async def _readies(events: AsyncIterable[Ready], brick: str, watch: Watch) -> None:
    async for event in events:
        if event.brick == brick:
            watch.record(ready=True)


async def _failures(events: AsyncIterable[Failed], brick: str, watch: Watch) -> None:
    async for event in events:
        if event.brick == brick:
            watch.record(ready=False, given_up=event.problem.category is Category.COULD_NOT_START)


@asynccontextmanager
async def watching(bus: Bus, brick: str) -> AsyncGenerator[Watch]:
    watch = Watch()
    async with bus.subscribed(Ready) as readies, bus.subscribed(Failed) as failures, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(_readies, readies, brick, watch)
        _ = tasks.start_soon(_failures, failures, brick, watch)
        try:
            yield watch
        finally:
            tasks.cancel_scope.cancel()


class Trial:
    def __init__(self, publish: Publish) -> None:
        self.watch: Watch = Watch()
        self._publish: Publish = publish
        self._last: Ready | Failed | None = None
        self._live: bool = False

    @property
    def refusal(self) -> str:
        match self._last:
            case Failed(problem=problem):
                return f"{problem.message}: {problem.detail}"
            case _:
                return ""

    async def __call__(self, event: Event, /) -> None:
        if isinstance(event, Ready | Failed):
            self._last = event
            self.watch.record(ready=isinstance(event, Ready))
            if not self._live:
                return
        await self._publish(event)

    async def adopted(self) -> None:
        self._live = True
        if self._last is not None:
            await self._publish(self._last)


@dataclass(frozen=True, slots=True, kw_only=True)
class Tried[P]:
    standby: Standby[P]
    trial: Trial

    @property
    def port(self) -> P:
        return self.standby.port

    async def hand_over(self) -> None:
        self.standby.hand_over()
        await self.trial.adopted()

    def drop(self) -> None:
        self.standby.drop()


@dataclass(frozen=True, slots=True, kw_only=True)
class Refusal:
    reason: str


async def tried[P](
    switch: Switched[P], opening: Callable[[Publish], AbstractAsyncContextManager[P]], publish: Publish
) -> Tried[P] | Refusal:
    trial = Trial(publish)
    standby = await switch.standby(opening(trial))
    if await trial.watch.settled():
        return Tried(standby=standby, trial=trial)
    standby.drop()
    return Refusal(reason=trial.refusal)


def draining_of(settings: Settings, port: str) -> Draining:
    return Draining(port=port, after=settings.drain_after)
