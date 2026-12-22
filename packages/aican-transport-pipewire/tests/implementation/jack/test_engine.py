import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, AbstractContextManager, aclosing
from dataclasses import replace
from typing import Final

import anyio
import pytest
from aican_kernel.adapter import Context
from aican_kernel.events import Event, Failed, Ready
from aican_kernel.problems import Category
from aican_testing.transport_conformance import Recorded, context
from aican_transport.capabilities import NO_CAPABILITIES
from aican_transport.ports import Transport
from aican_transport.received import Frame, Overrun, Received, Underrun
from aican_transport_pipewire.domain.devices import Wanted
from aican_transport_pipewire.implementation.jack.engine import DeviceError, opened_device

pytestmark = pytest.mark.anyio
served = pytest.mark.usefixtures("pipewire")

NAMED: Final = Wanted(capture="aican-test-sink", playback="aican-test-sink", buffer=20, queue=256)
LATE: Final = replace(NAMED, capture="aican-test-late", playback="aican-test-late")
UNNAMED: Final = replace(NAMED, capture=None, playback=None)
LONGER_THAN_THE_SOUND_AHEAD: Final = 0.06
LONGER_THAN_TWO_FRAMES: Final = 0.05


class Told:
    def __init__(self) -> None:
        self.events: list[Event] = []
        self.published: anyio.Event = anyio.Event()

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)
        self.published.set()

    def context(self) -> Context:
        return Context(brick="transport", clock=time.monotonic, publish=self, section=dict)

    def said(self) -> list[Category | str]:
        return [
            event.problem.category if isinstance(event, Failed) else type(event).__name__
            for event in self.events
            if isinstance(event, Failed | Ready)
        ]


async def unchanged() -> AsyncGenerator[str]:
    await anyio.sleep_forever()
    yield ""


def device(wanted: Wanted, context: Context) -> AbstractAsyncContextManager[Transport]:
    return opened_device(wanted, context, unchanged)


def pause(seconds: float) -> None:
    time.sleep(seconds)


def loud(size: int, _due: float) -> bytes:
    return (b"\x00\x20" * size)[:size]


async def heard_until(transport: Transport, wanted: Callable[[Received], bool]) -> Received:
    with anyio.fail_after(10):
        async with aclosing(transport.carry(loud)) as received:
            async for each in received:
                if wanted(each):
                    return each
    raise AssertionError


async def exhausted(received: AsyncGenerator[Received]) -> None:
    with anyio.fail_after(10):
        async for _ in received:
            pass


def is_sound(item: Received) -> bool:
    return isinstance(item, Frame) and any(item.pcm)


async def pw_cli(*arguments: str) -> None:
    _ = await anyio.run_process(["pw-cli", *arguments])


async def settled(told: Told, count: int) -> None:
    with anyio.fail_after(10):
        while len(told.said()) < count:
            told.published = anyio.Event()
            await told.published.wait()


@served
async def test_what_is_played_to_a_sink_is_heard_from_its_monitor() -> None:
    async with device(NAMED, context({})) as transport:
        assert is_sound(await heard_until(transport, is_sound))


@served
async def test_sound_is_heard_and_pulled_with_the_clock_of_the_event_loop() -> None:
    outgoing = Recorded()
    bridge = Context(brick="transport", clock=anyio.current_time, publish=Told(), section=dict)
    async with device(NAMED, bridge) as transport:
        with anyio.fail_after(10):
            async with aclosing(transport.carry(outgoing)) as received:
                while not outgoing.asked:
                    _ = await anext(received)


@served
async def test_it_connects_to_the_source_and_sink_of_the_echo_canceller() -> None:
    told = Told()
    wanted = replace(NAMED, capture="aican-test-aec-source", playback="aican-test-aec-sink")
    async with device(wanted, told.context()) as transport:
        _ = await heard_until(transport, lambda item: isinstance(item, Frame))
    assert told.said() == []


@served
async def test_each_sound_pulled_is_due_later_than_the_one_before_it() -> None:
    outgoing = Recorded()
    started = time.monotonic()
    async with device(NAMED, context({})) as transport:
        with anyio.fail_after(10):
            async with aclosing(transport.carry(outgoing)) as received:
                while len(outgoing.asked) < 4:
                    _ = await anext(received)
    dues = [due for _, due in outgoing.asked]
    assert [started, *dues] == sorted({started, *dues})


@served
async def test_a_bridge_that_pauses_is_told_of_the_sound_it_missed() -> None:
    async with device(NAMED, context({})) as transport:
        with anyio.fail_after(10):
            async with aclosing(transport.carry(loud)) as received:
                _ = await anext(received)
                pause(LONGER_THAN_THE_SOUND_AHEAD)
                while not isinstance(await anext(received), Underrun):
                    pass


@served
async def test_a_bridge_that_reads_late_loses_the_oldest_frames_and_is_told() -> None:
    async with device(replace(NAMED, queue=1), context({})) as transport:
        with anyio.fail_after(10):
            async with aclosing(transport.carry(loud)) as received:
                _ = await anext(received)
                await anyio.sleep(LONGER_THAN_TWO_FRAMES)
                assert isinstance(await anext(received), Overrun)


@served
async def test_a_device_that_is_missing_then_found_is_told(create: Callable[[str], Awaitable[None]]) -> None:
    told = Told()
    async with device(LATE, told.context()):
        await create("aican-test-late")
        await settled(told, 3)
    assert told.said() == [Category.RECOVERING, Category.RECOVERING, "Ready"]


@served
async def test_a_problem_told_is_also_logged(caplog: pytest.LogCaptureFixture) -> None:
    async with device(LATE, context({})):
        pass
    assert "the capture device is missing: no node named aican-test-late" in caplog.text


@served
async def test_a_device_that_is_lost_is_told(create: Callable[[str], Awaitable[None]]) -> None:
    told = Told()
    await create("aican-test-late")
    async with device(LATE, told.context()):
        await pw_cli("destroy", "aican-test-late")
        await settled(told, 2)
    assert told.said() == [Category.RECOVERING, Category.RECOVERING]


@served
async def test_without_a_name_and_without_a_default_device_the_transport_says_none_is_there() -> None:
    told = Told()
    async with device(UNNAMED, told.context()):
        pass
    assert [event.problem.detail for event in told.events if isinstance(event, Failed)] == [
        "no default device",
        "no default device",
    ]


async def test_pipewire_stopping_ends_the_carry_and_is_told(pipewire: Callable[[], None]) -> None:
    told = Told()
    with pytest.RaisesGroup(DeviceError, flatten_subgroups=True):
        async with device(NAMED, told.context()) as transport:
            _ = await heard_until(transport, lambda item: stopping(pipewire, item))
    assert Category.STOPPED_WHILE_RUNNING in told.said()


async def test_pipewire_stopping_with_no_cycle_waiting_ends_the_carry(
    halting: tuple[Callable[[], None], Callable[[], None]],
) -> None:
    freeze, kill = halting
    with pytest.RaisesGroup(DeviceError, flatten_subgroups=True):
        async with (
            device(NAMED, Told().context()) as transport,
            aclosing(transport.carry(loud)) as received,
        ):
            _ = await anext(received)
            freeze()
            await anyio.wait_all_tasks_blocked()
            kill()
            await exhausted(received)


def stopping(stop: Callable[[], None], _item: Received) -> bool:
    stop()
    return False


@pytest.mark.usefixtures("runtime")
async def test_without_a_server_the_transport_could_not_start() -> None:
    told = Told()
    with pytest.raises(DeviceError, match="cannot be reached"):
        async with device(NAMED, told.context()):
            pass
    assert told.said() == [Category.COULD_NOT_START]


async def test_a_graph_at_another_rate_could_not_start(
    serving: Callable[[int], AbstractContextManager[Callable[[], None]]],
) -> None:
    told = Told()
    with serving(44_100), pytest.raises(DeviceError, match="48000"):
        async with device(NAMED, told.context()):
            pass
    assert told.said() == [Category.COULD_NOT_START]


@served
async def test_it_says_it_can_be_open_twice_and_cancels_no_echo() -> None:
    async with device(NAMED, context({})) as transport:
        assert transport.capabilities == replace(NO_CAPABILITIES, overlaps=True)


@served
async def test_it_is_left_while_another_client_still_runs() -> None:
    async with (
        device(NAMED, context({})),
        device(NAMED, context({})) as second,
    ):
        assert is_sound(await heard_until(second, is_sound))


@served
async def test_a_discard_while_carrying_leaves_the_sound_coming() -> None:
    async with device(NAMED, context({})) as transport:
        with anyio.fail_after(10):
            async with aclosing(transport.carry(loud)) as received:
                _ = await anext(received)
                transport.discard()
                while not is_sound(await anext(received)):
                    pass


async def test_pipewire_stopping_while_nothing_is_carried_is_told(pipewire: Callable[[], None]) -> None:
    told = Told()
    async with device(NAMED, told.context()):
        pipewire()
        await settled(told, 1)
    assert told.said()[-1] == Category.STOPPED_WHILE_RUNNING


@served
async def test_a_named_device_is_found_while_it_is_the_default_one(
    choose: Callable[[str, str], Awaitable[None]],
) -> None:
    await choose("sink", "aican-test-sink")
    async with device(NAMED, context({})) as transport:
        assert is_sound(await heard_until(transport, is_sound))
