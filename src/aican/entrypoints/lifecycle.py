from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.events import Failed, Ready, Starting, Stopped
from aican_kernel.problems import Category, Problem

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterable, Callable
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Publish
    from aican_kernel.bus import Bus
    from aican_kernel.events import Event
    from anyio.abc import TaskGroup, TaskStatus

LAST_WORD: Final = 1.0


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
async def published[P](brick: str, opening: AbstractAsyncContextManager[P], publish: Publish) -> AsyncGenerator[P]:
    await publish(Starting(brick=brick))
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
    finally:
        with anyio.move_on_after(LAST_WORD, shield=True):
            await publish(Stopped(brick=brick))


async def _held[P](
    opening: AbstractAsyncContextManager[P], retired: anyio.Event, *, task_status: TaskStatus[P]
) -> None:
    async with opening as port:
        task_status.started(port)
        await retired.wait()


class Standby[P]:
    def __init__(self, port: P, switched: Switched[P], retired: anyio.Event) -> None:
        self.port: P = port
        self._switched: Switched[P] = switched
        self._retired: anyio.Event = retired

    def adopt(self) -> None:
        self._switched.adopt(self.port, self._retired)

    def drop(self) -> None:
        self._switched.drop(self._retired)


class Switched[P]:
    def __init__(self, current: P, retired: anyio.Event, tasks: TaskGroup) -> None:
        self.current: P = current
        self._retired: anyio.Event = retired
        self._waiting: list[anyio.Event] = []
        self._tasks: TaskGroup = tasks

    async def standby(self, opening: AbstractAsyncContextManager[P]) -> Standby[P]:
        retired = anyio.Event()
        port = cast("P", await self._tasks.start(_held, opening, retired))
        self._waiting.append(retired)
        return Standby(port, self, retired)

    def adopt(self, port: P, retired: anyio.Event) -> None:
        self._waiting.remove(retired)
        retiring, self.current, self._retired = self._retired, port, retired
        retiring.set()

    def drop(self, retired: anyio.Event) -> None:
        self._waiting.remove(retired)
        retired.set()

    async def switch(self, opening: AbstractAsyncContextManager[P]) -> None:
        (await self.standby(opening)).adopt()

    def retire(self) -> None:
        for waiting in self._waiting:
            waiting.set()
        self._retired.set()


@asynccontextmanager
async def switched[P](opening: AbstractAsyncContextManager[P]) -> AsyncGenerator[Switched[P]]:
    async with anyio.create_task_group() as tasks:
        retired = anyio.Event()
        switch = Switched(cast("P", await tasks.start(_held, opening, retired)), retired, tasks)
        try:
            yield switch
        finally:
            switch.retire()


class Watch:
    def __init__(self) -> None:
        self.ready: bool | None = None
        self._changed: anyio.Event = anyio.Event()

    def record(self, *, ready: bool) -> None:
        self.ready = ready
        changed, self._changed = self._changed, anyio.Event()
        changed.set()

    async def settled(self) -> bool:
        while self.ready is None:
            await self._changed.wait()
        return self.ready

    async def until_ready(self) -> None:
        while self.ready is not True:
            await self._changed.wait()

    async def is_ready(self) -> bool:
        return self.ready is True


async def _readies(events: AsyncIterable[Ready], brick: str, watch: Watch) -> None:
    async for event in events:
        if event.brick == brick:
            watch.record(ready=True)


async def _failures(events: AsyncIterable[Failed], brick: str, watch: Watch) -> None:
    async for event in events:
        if event.brick == brick:
            watch.record(ready=False)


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

    async def adopt(self) -> None:
        self.standby.adopt()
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
