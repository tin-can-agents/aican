from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field

import anyio
import pytest
from aican_kernel.bus import Bus
from aican_kernel.events import Event, Failed, Ready, Starting, Stopped
from aican_kernel.problems import Category, Problem

from aican.entrypoints.lifecycle import published, switched, watching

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


async def test_a_standby_is_entered_without_taking_the_place_of_the_running_adapter() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first")) as switch:
        standby = await switch.standby(adapters.opened("second"))
        assert (standby.port, switch.current) == ("second", "first")


async def test_a_standby_that_is_adopted_takes_the_place_and_the_old_adapter_leaves() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first")) as switch:
        standby = await switch.standby(adapters.opened("second"))
        standby.adopt()
        await anyio.wait_all_tasks_blocked()
        assert (switch.current, adapters.log) == ("second", ["enter first", "enter second", "exit first"])


async def test_a_standby_that_is_dropped_leaves_and_the_running_adapter_stays() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first")) as switch:
        standby = await switch.standby(adapters.opened("second"))
        standby.drop()
        await anyio.wait_all_tasks_blocked()
        assert (switch.current, adapters.log) == ("first", ["enter first", "enter second", "exit second"])


BRICK = "speech_synthesis"


async def told_to(watch_bus: Bus, *events: Event) -> None:
    await anyio.wait_all_tasks_blocked()
    for event in events:
        await watch_bus.publish(event)
    await anyio.wait_all_tasks_blocked()


async def test_a_watch_knows_nothing_until_its_brick_speaks() -> None:
    bus = Bus(buffer=8)
    async with watching(bus, BRICK) as watch:
        await told_to(bus, Ready(brick="other"))
        assert watch.ready is None


async def test_a_watch_ignores_the_failure_of_another_brick() -> None:
    bus = Bus(buffer=8)
    problem = Problem(category=Category.RECOVERING, message="down", detail="refused")
    async with watching(bus, BRICK) as watch:
        await told_to(bus, Failed(brick="other", problem=problem))
        assert watch.ready is None


async def test_a_watch_is_ready_once_its_brick_is() -> None:
    bus = Bus(buffer=8)
    async with watching(bus, BRICK) as watch:
        await told_to(bus, Ready(brick=BRICK))
        assert (watch.ready, await watch.is_ready(), await watch.settled()) == (True, True, True)


async def test_a_watch_is_not_ready_once_its_brick_failed() -> None:
    bus = Bus(buffer=8)
    problem = Problem(category=Category.RECOVERING, message="down", detail="refused")
    async with watching(bus, BRICK) as watch:
        await told_to(bus, Failed(brick=BRICK, problem=problem))
        assert (watch.ready, await watch.is_ready(), await watch.settled()) == (False, False, False)


async def test_a_watch_that_waits_wakes_when_its_brick_is_ready() -> None:
    bus = Bus(buffer=8)
    problem = Problem(category=Category.RECOVERING, message="down", detail="refused")
    async with watching(bus, BRICK) as watch, anyio.create_task_group() as tasks:
        await told_to(bus, Failed(brick=BRICK, problem=problem))
        woken = anyio.Event()

        async def waiting() -> None:
            await watch.until_ready()
            woken.set()

        _ = tasks.start_soon(waiting)
        await anyio.wait_all_tasks_blocked()
        assert not woken.is_set()
        await told_to(bus, Ready(brick=BRICK))
        assert woken.is_set()


async def test_a_watch_that_waits_for_the_first_word_wakes_on_it() -> None:
    bus = Bus(buffer=8)
    async with watching(bus, BRICK) as watch, anyio.create_task_group() as tasks:
        spoken: list[bool] = []

        async def waiting() -> None:
            spoken.append(await watch.settled())

        _ = tasks.start_soon(waiting)
        await told_to(bus, Ready(brick=BRICK))
        assert spoken == [True]


async def test_a_watch_never_ends_a_task_of_the_caller_when_it_is_left() -> None:
    bus = Bus(buffer=8)
    async with watching(bus, BRICK):
        pass
    await told_to(bus, Ready(brick=BRICK))


async def test_leaving_a_switch_leaves_a_standby_nobody_adopted() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first")) as switch:
        _ = await switch.standby(adapters.opened("second"))
    assert sorted(adapters.log) == ["enter first", "enter second", "exit first", "exit second"]
