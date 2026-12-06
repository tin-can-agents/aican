from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field

import anyio
import pytest
from aican_kernel.events import Event, Failed, Ready, Starting, Stopped
from aican_kernel.problems import Category, Problem

from aican.entrypoints.lifecycle import published, switched

pytestmark = pytest.mark.anyio


class Published(list[Event]):
    async def __call__(self, event: Event, /) -> None:
        self.append(event)


@dataclass(slots=True)
class Adapters:
    log: list[str] = field(default_factory=list)

    @asynccontextmanager
    async def opened(self, name: str) -> AsyncGenerator[str]:
        self.log.append(f"enter {name}")
        try:
            yield name
        finally:
            self.log.append(f"exit {name}")


class BrokenError(RuntimeError):
    pass


NO_DEVICE = "no device"
LOST = "lost"


class Refusing:
    async def __aenter__(self) -> str:
        raise BrokenError(NO_DEVICE)

    async def __aexit__(self, *_exception: object) -> None:
        return None


async def published_around(opening: AbstractAsyncContextManager[str]) -> Published:
    events = Published()
    async with published("transport", opening, events):
        pass
    return events


async def published_around_a_failure() -> Published:
    events = Published()
    with pytest.raises(BrokenError):
        async with published("transport", Adapters().opened("loopback"), events):
            raise BrokenError(LOST)
    return events


async def test_an_adapter_entered_publishes_that_it_starts_then_is_ready_then_stops() -> None:
    assert await published_around(Adapters().opened("loopback")) == [
        Starting(brick="transport"),
        Ready(brick="transport"),
        Stopped(brick="transport"),
    ]


async def test_an_adapter_that_cannot_start_publishes_its_problem() -> None:
    events = Published()
    with pytest.raises(BrokenError):
        async with published("transport", Refusing(), events):
            pass
    assert events[1] == Failed(
        brick="transport",
        problem=Problem(
            category=Category.COULD_NOT_START, message="transport could not start", detail="BrokenError: no device"
        ),
    )


async def test_an_adapter_that_fails_while_running_says_so() -> None:
    events = await published_around_a_failure()
    assert events[2] == Failed(
        brick="transport",
        problem=Problem(
            category=Category.STOPPED_WHILE_RUNNING,
            message="transport stopped while running",
            detail="BrokenError: lost",
        ),
    )


async def test_an_adapter_that_fails_still_publishes_that_it_stopped() -> None:
    assert (await published_around_a_failure())[-1] == Stopped(brick="transport")


async def test_a_switch_gives_the_adapter_entered() -> None:
    async with switched(Adapters().opened("first")) as switch:
        assert switch.current == "first"


async def test_a_switch_takes_the_new_adapter() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first")) as switch:
        await switch.switch(adapters.opened("second"))
        assert switch.current == "second"


async def entered_then_switched(adapters: Adapters) -> None:
    async with switched(adapters.opened("first")) as switch:
        await switch.switch(adapters.opened("second"))
        await anyio.wait_all_tasks_blocked()
        adapters.log.append("switched")


async def test_a_switch_enters_the_new_adapter_before_it_leaves_the_old_one() -> None:
    adapters = Adapters()
    await entered_then_switched(adapters)
    assert adapters.log[:3] == ["enter first", "enter second", "exit first"]


async def test_leaving_a_switch_leaves_the_adapter_it_holds() -> None:
    adapters = Adapters()
    await entered_then_switched(adapters)
    assert adapters.log[3:] == ["switched", "exit second"]
