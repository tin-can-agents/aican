from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from functools import partial

import anyio
import pytest

from aican.entrypoints.commands.session import START, STOP
from aican.entrypoints.standby import Awake, Sentry, standing
from aican.features.conversation.domain.turn_taking import AgentsChanged, AssistantBusy, AssistantIdle, TurnOver
from aican.features.standby.domain.standby import EndConfirmed, HungUp

pytestmark = pytest.mark.anyio

LONG = 60.0
SHORT = 0.01


@dataclass(slots=True, kw_only=True)
class Bridge:
    after: float = LONG
    done: list[str] = field(default_factory=list[str])

    def call(self) -> None:
        self.done.append("called")

    async def leave(self) -> None:
        self.done.append("left")

    def grace(self) -> float:
        self.done.append("grace")
        return self.after

    @property
    def awake(self) -> Awake:
        return Awake(call=self.call, leave=self.leave, grace=self.grace)


@asynccontextmanager
async def watching(bridge: Bridge) -> AsyncGenerator[Sentry]:
    with standing() as sentry:
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(partial(sentry.watch, bridge.awake, tells_presence=True, there=frozenset()))
            yield sentry
            tasks.cancel_scope.cancel()


async def after(*tellings: Callable[[Sentry], None], delay: float = LONG) -> tuple[list[str], bool]:
    bridge = Bridge(after=delay)
    async with watching(bridge) as sentry:
        for tell in tellings:
            tell(sentry)
        await anyio.wait_all_tasks_blocked()
        return bridge.done, sentry.woken.is_set()


def arriving(sentry: Sentry) -> None:
    sentry.arrived("marc")


def leaving(sentry: Sentry) -> None:
    sentry.departed("marc")


def hanging_up(sentry: Sentry) -> None:
    sentry.tell(HungUp())


def working(sentry: Sentry) -> None:
    sentry.worked(AssistantBusy(at=0.0))


def done(sentry: Sentry) -> None:
    sentry.worked(AssistantIdle())
    sentry.worked(TurnOver())


def agents(sentry: Sentry) -> None:
    sentry.worked(AgentsChanged(at_work=1, at=0.0))


def switching_to_presence(sentry: Sentry) -> None:
    sentry.transport_changed(tells_presence=True)


async def test_a_new_transport_forgets_who_was_there_and_starts_the_grace_delay() -> None:
    assert (await after(arriving, switching_to_presence))[0] == ["grace"]


async def test_an_arrival_wakes_the_bridge() -> None:
    assert await after(arriving) == ([], True)


async def test_nothing_wakes_the_bridge_by_itself() -> None:
    assert await after() == ([], False)


async def test_an_arrival_after_a_goodbye_calls_the_agent() -> None:
    assert (await after(arriving, hanging_up, leaving, arriving))[0] == ["grace", "called"]


async def test_a_program_that_resumes_after_a_goodbye_calls_the_agent() -> None:
    assert (await after(arriving, hanging_up, Sentry.called))[0] == ["called"]


async def test_a_departure_starts_the_grace_delay() -> None:
    assert (await after(arriving, leaving))[0] == ["grace"]


async def test_a_turn_under_way_holds_the_grace_delay() -> None:
    assert (await after(arriving, working, leaving))[0] == []


async def test_the_end_of_the_turn_starts_the_grace_delay() -> None:
    assert (await after(arriving, working, leaving, done))[0] == ["grace"]


async def test_agents_at_work_hold_the_grace_delay() -> None:
    assert (await after(arriving, agents, leaving))[0] == []


async def test_words_start_the_grace_delay_again() -> None:
    assert (await after(arriving, leaving, Sentry.spoke))[0] == ["grace", "grace"]


async def test_the_bridge_sleeps_after_the_grace_delay() -> None:
    async with watching(Bridge(after=SHORT)) as sentry:
        arriving(sentry)
        leaving(sentry)
        with anyio.fail_after(5.0):
            await sentry.asleep.wait()
        assert sentry.asleep.is_set()


async def test_a_confirmed_end_puts_the_bridge_to_sleep_with_the_speaker_still_there() -> None:
    async with watching(Bridge()) as sentry:
        arriving(sentry)
        sentry.tell(EndConfirmed())
        with anyio.fail_after(5.0):
            await sentry.asleep.wait()
        assert sentry.asleep.is_set()


async def orders(*numbers: int) -> AsyncIterator[int]:
    for number in numbers:
        yield number


async def test_the_orders_of_the_terminal_start_and_end_a_session() -> None:
    bridge = Bridge()
    async with watching(bridge) as sentry:
        await sentry.ordered(orders(START, STOP))
        await anyio.wait_all_tasks_blocked()
        woken = sentry.woken.is_set()
    assert (bridge.done, woken) == (["grace", "left"], True)


async def test_what_is_told_once_the_bridge_stopped_watching_is_dropped() -> None:
    bridge = Bridge()
    async with watching(bridge) as sentry:
        await anyio.wait_all_tasks_blocked()
    arriving(sentry)
    assert bridge.done == []
