from collections import defaultdict
from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field

import anyio
import pytest
from aican_kernel.adapter import Publish
from aican_kernel.bus import Bus
from aican_kernel.events import Event, Failed, Ready, Starting, Stopped
from aican_kernel.problems import Category, Problem
from anyio.abc import TaskGroup

from aican.entrypoints.lifecycle import (
    Cut,
    Draining,
    Refusal,
    Retirements,
    Switched,
    Trial,
    Tried,
    Watch,
    announced,
    published,
    switched,
    tried,
    watching,
)

pytestmark = pytest.mark.anyio


class Published(list[Event]):
    async def __call__(self, event: Event, /) -> None:
        self.append(event)


PROMPTLY = 1.0


@dataclass(slots=True)
class Adapters:
    log: list[str] = field(default_factory=list)
    gone: defaultdict[str, anyio.Event] = field(default_factory=lambda: defaultdict(anyio.Event))

    @asynccontextmanager
    async def opened(self, name: str) -> AsyncGenerator[str]:
        self.log.append(f"enter {name}")
        try:
            yield name
        finally:
            self.log.append(f"exit {name}")
            self.gone[name].set()

    async def left(self, name: str) -> None:
        with anyio.fail_after(PROMPTLY):
            await self.gone[name].wait()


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


async def test_an_adapter_that_says_its_own_readiness_is_only_announced_starting_and_stopping() -> None:
    events = Published()
    async with announced("speech_synthesis", Adapters().opened("voice"), events):
        pass
    assert events == [Starting(brick="speech_synthesis"), Stopped(brick="speech_synthesis")]


async def test_an_adapter_announced_that_cannot_start_still_says_it_stopped() -> None:
    events = Published()
    with pytest.raises(BrokenError):
        async with announced("speech_synthesis", Refusing(), events):
            pass
    assert events == [Starting(brick="speech_synthesis"), Stopped(brick="speech_synthesis")]


PORT = "speech_recognition"
PATIENT = Draining(port=PORT, after=60.0)
HURRIED = Draining(port=PORT, after=0.01)
PAST_THE_DELAY = 0.02


async def test_a_switch_gives_the_adapter_entered() -> None:
    async with switched(Adapters().opened("first"), PATIENT) as switch:
        assert switch.current == "first"


async def test_a_switch_takes_the_new_adapter() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first"), PATIENT) as switch:
        await switch.switch(adapters.opened("second"))
        assert switch.current == "second"


async def entered_then_switched(adapters: Adapters) -> None:
    async with switched(adapters.opened("first"), PATIENT) as switch:
        await switch.switch(adapters.opened("second"))
        await adapters.left("first")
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
    async with switched(adapters.opened("first"), PATIENT) as switch:
        standby = await switch.standby(adapters.opened("second"))
        assert (standby.port, switch.current) == ("second", "first")


async def test_a_standby_handed_over_takes_the_place_and_the_idle_old_adapter_leaves() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first"), PATIENT) as switch:
        (await switch.standby(adapters.opened("second"))).hand_over()
        await adapters.left("first")
        assert (switch.current, adapters.log) == ("second", ["enter first", "enter second", "exit first"])


@dataclass(slots=True)
class Work:
    begun: anyio.Event = field(default_factory=anyio.Event)
    done: anyio.Event = field(default_factory=anyio.Event)
    ended: anyio.Event = field(default_factory=anyio.Event)
    reached: list[str] = field(default_factory=list)
    outcomes: list[str | Cut] = field(default_factory=list)

    async def __call__(self, port: str) -> str:
        self.reached.append(port)
        self.begun.set()
        await self.done.wait()
        return f"done by {port}"

    async def run(self, switch: Switched[str]) -> None:
        self.outcomes.append(await switch.call(self))
        self.ended.set()

    async def failing(self, port: str) -> str:
        _ = await self(port)
        raise FailingError(LOST)

    async def failed(self, switch: Switched[str]) -> None:
        try:
            _ = await switch.call(self.failing)
        except FailingError:
            self.outcomes.append("failed")


class FailingError(RuntimeError):
    pass


async def instant(port: str) -> str:
    await anyio.lowlevel.checkpoint()
    return f"done by {port}"


async def under_way(switch: Switched[str], work: Work, tasks: TaskGroup) -> None:
    _ = tasks.start_soon(work.run, switch)
    await work.begun.wait()


async def test_a_call_reaches_the_running_adapter_and_gives_its_result() -> None:
    async with switched(Adapters().opened("first"), PATIENT) as switch:
        assert await switch.call(instant) == "done by first"


async def test_a_call_under_way_ends_on_the_old_adapter_while_new_calls_reach_the_new_one() -> None:
    adapters, work = Adapters(), Work()
    async with switched(adapters.opened("first"), PATIENT) as switch, anyio.create_task_group() as tasks:
        await under_way(switch, work, tasks)
        await switch.switch(adapters.opened("second"))
        later = await switch.call(instant)
        work.done.set()
        await work.ended.wait()
        assert (work.outcomes, later) == (["done by first"], "done by second")


async def test_the_old_adapter_leaves_as_soon_as_its_last_call_ends() -> None:
    adapters, work = Adapters(), Work()
    async with switched(adapters.opened("first"), PATIENT) as switch, anyio.create_task_group() as tasks:
        await under_way(switch, work, tasks)
        await switch.switch(adapters.opened("second"))
        work.done.set()
        await adapters.left("first")
        assert adapters.log == ["enter first", "enter second", "exit first"]


async def test_the_old_adapter_leaves_once_its_last_call_fails() -> None:
    adapters, work = Adapters(), Work()
    async with switched(adapters.opened("first"), PATIENT) as switch, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(work.failed, switch)
        await work.begun.wait()
        await switch.switch(adapters.opened("second"))
        work.done.set()
        await adapters.left("first")
        assert (work.outcomes, adapters.log) == (["failed"], ["enter first", "enter second", "exit first"])


async def test_the_old_adapter_leaves_once_its_last_call_is_cancelled_by_its_caller() -> None:
    adapters, work = Adapters(), Work()
    async with switched(adapters.opened("first"), PATIENT) as switch, anyio.create_task_group() as tasks:
        await under_way(switch, work, tasks)
        await switch.switch(adapters.opened("second"))
        tasks.cancel_scope.cancel()
    assert (adapters.log[:3], work.outcomes) == (["enter first", "enter second", "exit first"], [])


async def test_past_the_delay_a_call_under_way_is_cut_and_the_old_adapter_leaves() -> None:
    adapters, work = Adapters(), Work()
    async with switched(adapters.opened("first"), HURRIED) as switch, anyio.create_task_group() as tasks:
        await under_way(switch, work, tasks)
        await switch.switch(adapters.opened("second"))
        await adapters.left("first")
        assert (work.outcomes, adapters.log) == ([Cut(port=PORT)], ["enter first", "enter second", "exit first"])


async def test_a_call_cut_past_the_delay_is_logged_as_a_warning_naming_the_port(
    caplog: pytest.LogCaptureFixture,
) -> None:
    adapters, work = Adapters(), Work()
    async with switched(adapters.opened("first"), HURRIED) as switch, anyio.create_task_group() as tasks:
        await under_way(switch, work, tasks)
        await switch.switch(adapters.opened("second"))
        await adapters.left("first")
    assert [(record.levelname, record.getMessage()) for record in caplog.records] == [
        (
            "WARNING",
            "the speech_recognition replaced by a reload still ran 1 calls after 0.01 s: they are cut and it is closed",
        )
    ]


async def test_a_held_adapter_stays_open_past_the_delay_after_a_switch() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first"), HURRIED) as switch:
        held = switch.held()
        await switch.switch(adapters.opened("second"))
        await anyio.sleep(PAST_THE_DELAY)
        assert (held.port, adapters.log) == ("first", ["enter first", "enter second"])


async def test_a_held_adapter_leaves_once_released_when_nothing_runs_on_it() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first"), PATIENT) as switch:
        held = switch.held()
        await switch.switch(adapters.opened("second"))
        held.released()
        await adapters.left("first")
        assert adapters.log == ["enter first", "enter second", "exit first"]


async def test_an_adapter_held_twice_stays_until_both_are_released() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first"), PATIENT) as switch:
        first, second = switch.held(), switch.held()
        await switch.switch(adapters.opened("second"))
        first.released()
        await anyio.wait_all_tasks_blocked()
        assert (second.port, adapters.log) == ("first", ["enter first", "enter second"])


async def test_the_delay_starts_once_the_last_hold_is_released() -> None:
    adapters, work = Adapters(), Work()
    async with switched(adapters.opened("first"), HURRIED) as switch, anyio.create_task_group() as tasks:
        held = switch.held()
        await under_way(switch, work, tasks)
        await switch.switch(adapters.opened("second"))
        await anyio.sleep(PAST_THE_DELAY)
        uncut = list(work.outcomes)
        held.released()
        await adapters.left("first")
        assert (uncut, work.outcomes) == ([], [Cut(port=PORT)])


async def test_a_held_adapter_is_told_once_another_takes_its_place() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first"), PATIENT) as switch:
        held = switch.held()
        await switch.switch(adapters.opened("second"))
        assert held.replaced.is_set()


async def test_a_held_adapter_still_in_place_is_not_told_it_was_replaced() -> None:
    async with switched(Adapters().opened("first"), PATIENT) as switch:
        assert not switch.held().replaced.is_set()


async def test_leaving_a_switch_leaves_an_adapter_still_held() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first"), PATIENT) as switch:
        _ = switch.held()
        await switch.switch(adapters.opened("second"))
    assert sorted(adapters.log) == ["enter first", "enter second", "exit first", "exit second"]


async def test_the_retirements_due_release_every_adapter_held_until_then() -> None:
    adapters, retirements = Adapters(), Retirements()
    async with switched(adapters.opened("first"), PATIENT) as switch:
        held = retirements.held(switch)
        await switch.switch(adapters.opened("second"))
        due = retirements.due()
        _ = retirements.held(switch)
        await switch.switch(adapters.opened("third"))
        due()
        await adapters.left("first")
        assert (held, sorted(adapters.log)) == (
            "first",
            ["enter first", "enter second", "enter third", "exit first"],
        )


async def test_a_standby_that_is_dropped_leaves_and_the_running_adapter_stays() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first"), PATIENT) as switch:
        standby = await switch.standby(adapters.opened("second"))
        standby.drop()
        await adapters.left("second")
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
        await bus.publish(Ready(brick=BRICK))
        assert (await watch.settled(), watch.ready, await watch.is_ready()) == (True, True, True)


async def test_a_watch_is_not_ready_once_its_brick_failed() -> None:
    bus = Bus(buffer=8)
    problem = Problem(category=Category.RECOVERING, message="down", detail="refused")
    async with watching(bus, BRICK) as watch:
        await bus.publish(Failed(brick=BRICK, problem=problem))
        assert (await watch.settled(), watch.ready, await watch.is_ready()) == (False, False, False)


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


async def test_leaving_a_switch_leaves_a_standby_nobody_adopted() -> None:
    adapters = Adapters()
    async with switched(adapters.opened("first"), PATIENT) as switch:
        _ = await switch.standby(adapters.opened("second"))
    assert sorted(adapters.log) == ["enter first", "enter second", "exit first", "exit second"]


@dataclass(slots=True)
class Voice:
    says: tuple[Event, ...]
    log: list[str] = field(default_factory=list)
    publish: Publish | None = None
    gone: anyio.Event = field(default_factory=anyio.Event)

    def opened(self, publish: Publish) -> AbstractAsyncContextManager[str]:
        self.publish = publish
        return self._opened(publish)

    @asynccontextmanager
    async def _opened(self, publish: Publish) -> AsyncGenerator[str]:
        for event in self.says:
            await publish(event)
        try:
            yield "new"
        finally:
            self.log.append("exit new")
            self.gone.set()

    async def left(self) -> None:
        with anyio.fail_after(PROMPTLY):
            await self.gone.wait()


STARTING = Starting(brick=BRICK)
READY = Ready(brick=BRICK)
MUTE = Failed(brick=BRICK, problem=Problem(category=Category.RECOVERING, message="no voice", detail="refused"))


async def test_a_new_voice_that_cannot_speak_leaves_and_the_running_one_stays() -> None:
    adapters, voice, events = Adapters(), Voice((STARTING, MUTE)), Published()
    async with switched(adapters.opened("old"), PATIENT) as switch:
        outcome = await tried(switch, voice.opened, events)
        await voice.left()
        assert (outcome, switch.current, voice.log) == (Refusal(reason="no voice: refused"), "old", ["exit new"])
    assert events == [STARTING]


async def test_a_new_voice_that_is_ready_says_so_only_once_it_takes_over() -> None:
    adapters, voice, events = Adapters(), Voice((STARTING, READY)), Published()
    async with switched(adapters.opened("old"), PATIENT) as switch:
        outcome = await tried(switch, voice.opened, events)
        assert isinstance(outcome, Tried)
        assert (outcome.port, switch.current, list(events)) == ("new", "old", [STARTING])
        await outcome.hand_over()
        assert (switch.current, list(events)) == ("new", [STARTING, READY])


async def test_a_voice_that_took_over_says_its_troubles_at_once() -> None:
    adapters, voice, events = Adapters(), Voice((READY,)), Published()
    async with switched(adapters.opened("old"), PATIENT) as switch:
        outcome = await tried(switch, voice.opened, events)
        assert isinstance(outcome, Tried)
        await outcome.hand_over()
        assert voice.publish is not None
        await voice.publish(MUTE)
        assert list(events) == [READY, MUTE]


async def test_a_new_voice_that_is_dropped_never_says_it_was_ready() -> None:
    adapters, voice, events = Adapters(), Voice((READY,)), Published()
    async with switched(adapters.opened("old"), PATIENT) as switch:
        outcome = await tried(switch, voice.opened, events)
        assert isinstance(outcome, Tried)
        outcome.drop()
        await voice.left()
        assert (switch.current, voice.log, list(events)) == ("old", ["exit new"], [])


def test_a_trial_that_heard_nothing_has_no_reason_to_refuse() -> None:
    assert Trial(Published()).refusal == ""


async def test_a_voice_adopted_before_saying_anything_says_nothing() -> None:
    events = Published()
    await Trial(events).adopted()
    assert events == []


async def given_up_after(*failures: Failed) -> bool:
    bus = Bus(buffer=4)
    async with watching(bus, BRICK) as watch:
        for failure in failures:
            await told_to(bus, failure)
        return watch.given_up


def failed_for(category: Category) -> Failed:
    return Failed(brick=BRICK, problem=Problem(category=category, message="no voice", detail=""))


async def test_a_watch_whose_brick_could_not_start_has_given_up() -> None:
    assert await given_up_after(failed_for(Category.COULD_NOT_START), failed_for(Category.RECOVERING))


async def test_a_watch_whose_brick_recovers_has_not_given_up() -> None:
    assert not await given_up_after(failed_for(Category.RECOVERING))


async def test_a_watch_ready_at_last_has_not_given_up() -> None:
    watch = Watch()
    watch.record(ready=False, given_up=True)
    watch.record(ready=True)
    assert (watch.given_up, await watch.until_ready_or_given_up()) == (False, True)


async def test_a_watch_waits_for_its_brick_to_be_ready_or_to_give_up() -> None:
    watch = Watch()
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(watch.until_ready_or_given_up)
        await anyio.wait_all_tasks_blocked()
        watch.record(ready=False)
        await anyio.wait_all_tasks_blocked()
        watch.record(ready=False, given_up=True)
    assert watch.given_up


async def test_a_watch_waits_for_its_brick_to_be_lost() -> None:
    watch = Watch()
    watch.record(ready=True)
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(watch.until_lost)
        await anyio.wait_all_tasks_blocked()
        watch.record(ready=False)
    assert watch.ready is False
