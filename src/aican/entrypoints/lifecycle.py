from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.events import Failed, Ready, Starting, Stopped
from aican_kernel.problems import Category, Problem

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Publish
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


class Switched[P]:
    def __init__(self, current: P, retired: anyio.Event, tasks: TaskGroup) -> None:
        self.current: P = current
        self._retired: anyio.Event = retired
        self._tasks: TaskGroup = tasks

    async def switch(self, opening: AbstractAsyncContextManager[P]) -> None:
        retired = anyio.Event()
        port = cast("P", await self._tasks.start(_held, opening, retired))
        retiring, self.current, self._retired = self._retired, port, retired
        retiring.set()

    def retire(self) -> None:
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
