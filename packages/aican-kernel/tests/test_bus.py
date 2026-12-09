from typing import TYPE_CHECKING, Final

import anyio
import pytest
from aican_kernel.bus import Bus
from aican_kernel.events import Event, Ready, Reloaded, Stopped

if TYPE_CHECKING:
    from anyio.streams.memory import MemoryObjectReceiveStream

pytestmark = pytest.mark.anyio

PATIENCE: Final = 5.0


async def received_by_one[E: Event](kind: type[E], published: list[Event]) -> E:
    bus = Bus(buffer=len(published))
    async with bus.subscribed(kind) as events:
        for event in published:
            await bus.publish(event)
        with anyio.fail_after(PATIENCE):
            return await events.receive()


async def received_by_two(event: Event) -> tuple[Event, Event]:
    bus = Bus(buffer=1)
    async with bus.subscribed(Ready) as first, bus.subscribed(Ready) as second:
        await bus.publish(event)
        with anyio.fail_after(PATIENCE):
            return await first.receive(), await second.receive()


async def published_after_leaving(event: Event) -> bool:
    bus = Bus(buffer=0)
    async with bus.subscribed(Ready):
        pass
    with anyio.fail_after(PATIENCE):
        await bus.publish(event)
    return True


async def published_while_subscribed(event: Event) -> bool:
    bus = Bus(buffer=0)
    async with bus.subscribed(Ready):
        with anyio.fail_after(PATIENCE):
            await bus.publish(event)
    return True


async def held_back(events: MemoryObjectReceiveStream[Ready]) -> None:
    while not events.statistics().tasks_waiting_send:
        await anyio.lowlevel.checkpoint()


async def released_when_the_subscriber_leaves(event: Event) -> bool:
    bus = Bus(buffer=0)
    released = anyio.Event()

    async def publish() -> None:
        await bus.publish(event)
        released.set()

    with anyio.fail_after(PATIENCE):
        async with anyio.create_task_group() as tasks:
            async with bus.subscribed(Ready) as events:
                _ = tasks.start_soon(publish)
                await held_back(events)
            await released.wait()
    return released.is_set()


async def test_a_subscriber_receives_an_event_of_its_kind() -> None:
    assert await received_by_one(Ready, [Ready(brick="transport")]) == Ready(brick="transport")


async def test_a_subscriber_receives_only_the_events_of_its_kind() -> None:
    published: list[Event] = [Ready(brick="transport"), Reloaded(changed=frozenset({"transport.adapter"}))]
    assert await received_by_one(Reloaded, published) == Reloaded(changed=frozenset({"transport.adapter"}))


async def test_every_subscriber_of_a_kind_receives_the_event() -> None:
    assert await received_by_two(Ready(brick="voice")) == (Ready(brick="voice"), Ready(brick="voice"))


async def test_an_event_nobody_awaits_any_more_is_published_without_waiting() -> None:
    assert await published_after_leaving(Ready(brick="voice"))


async def test_a_publisher_waiting_on_a_subscriber_is_released_when_it_leaves() -> None:
    assert await released_when_the_subscriber_leaves(Ready(brick="voice"))


async def test_a_subscriber_does_not_hold_the_events_of_another_kind() -> None:
    assert await published_while_subscribed(Stopped(brick="voice"))
