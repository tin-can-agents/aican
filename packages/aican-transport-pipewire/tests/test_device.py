import shutil
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AbstractContextManager, aclosing
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_kernel.adapter import Context, Section
from aican_kernel.events import Event, Failed, Ready
from aican_kernel.problems import Category
from aican_testing.transport_conformance import Recorded, context
from aican_transport.capabilities import NO_CAPABILITIES
from aican_transport.ports import Transport
from aican_transport.received import Frame, Overrun, Received, Underrun
from aican_transport_pipewire.adapter import PipeWireTransportAdapter
from aican_transport_pipewire.device import DeviceError

pytestmark = pytest.mark.anyio
served = pytest.mark.usefixtures("pipewire")

SECTION: Final[Section] = {"capture": "aican-test-sink", "playback": "aican-test-sink"}
LATE: Final[Section] = {"capture": "aican-test-late", "playback": "aican-test-late"}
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
        return Context(brick="transport", clock=time.monotonic, publish=self)

    def said(self) -> list[Category | str]:
        return [
            event.problem.category if isinstance(event, Failed) else type(event).__name__
            for event in self.events
            if isinstance(event, Failed | Ready)
        ]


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
    async with PipeWireTransportAdapter().opened(SECTION, context()) as transport:
        assert is_sound(await heard_until(transport, is_sound))


@served
async def test_sound_is_heard_and_pulled_with_the_clock_of_the_event_loop() -> None:
    outgoing = Recorded()
    bridge = Context(brick="transport", clock=anyio.current_time, publish=Told())
    async with PipeWireTransportAdapter().opened(SECTION, bridge) as transport:
        with anyio.fail_after(10):
            async with aclosing(transport.carry(outgoing)) as received:
                while not outgoing.asked:
                    _ = await anext(received)


@served
async def test_it_connects_to_the_source_and_sink_of_the_echo_canceller() -> None:
    told = Told()
    section = {"capture": "aican-test-aec-source", "playback": "aican-test-aec-sink"}
    async with PipeWireTransportAdapter().opened(section, told.context()) as transport:
        _ = await heard_until(transport, lambda item: isinstance(item, Frame))
    assert told.said() == []


@served
async def test_each_sound_pulled_is_due_later_than_the_one_before_it() -> None:
    outgoing = Recorded()
    started = time.monotonic()
    async with PipeWireTransportAdapter().opened(SECTION, context()) as transport:
        with anyio.fail_after(10):
            async with aclosing(transport.carry(outgoing)) as received:
                while len(outgoing.asked) < 4:
                    _ = await anext(received)
    dues = [due for _, due in outgoing.asked]
    assert [started, *dues] == sorted({started, *dues})


@served
async def test_a_bridge_that_pauses_is_told_of_the_sound_it_missed() -> None:
    async with PipeWireTransportAdapter().opened(SECTION, context()) as transport:
        with anyio.fail_after(10):
            async with aclosing(transport.carry(loud)) as received:
                _ = await anext(received)
                pause(LONGER_THAN_THE_SOUND_AHEAD)
                while not isinstance(await anext(received), Underrun):
                    pass


@served
async def test_a_bridge_that_reads_late_loses_the_oldest_frames_and_is_told() -> None:
    async with PipeWireTransportAdapter().opened({**SECTION, "queue": 1}, context()) as transport:
        with anyio.fail_after(10):
            async with aclosing(transport.carry(loud)) as received:
                _ = await anext(received)
                await anyio.sleep(LONGER_THAN_TWO_FRAMES)
                assert isinstance(await anext(received), Overrun)


@served
async def test_a_device_that_is_missing_then_found_is_told(create: Callable[[str], Awaitable[None]]) -> None:
    told = Told()
    async with PipeWireTransportAdapter().opened(LATE, told.context()):
        await create("aican-test-late")
        await settled(told, 3)
    assert told.said() == [Category.RECOVERING, Category.RECOVERING, "Ready"]


@served
async def test_a_problem_told_is_also_logged(caplog: pytest.LogCaptureFixture) -> None:
    async with PipeWireTransportAdapter().opened(LATE, context()):
        pass
    assert "the capture device is missing: no node named aican-test-late" in caplog.text


@served
async def test_a_device_that_is_lost_is_told(create: Callable[[str], Awaitable[None]]) -> None:
    told = Told()
    await create("aican-test-late")
    async with PipeWireTransportAdapter().opened(LATE, told.context()):
        await pw_cli("destroy", "aican-test-late")
        await settled(told, 2)
    assert told.said() == [Category.RECOVERING, Category.RECOVERING]


@served
async def test_without_a_name_and_without_a_default_device_the_transport_says_none_is_there() -> None:
    told = Told()
    async with PipeWireTransportAdapter().opened({}, told.context()):
        pass
    assert [event.problem.detail for event in told.events if isinstance(event, Failed)] == [
        "no default device",
        "no default device",
    ]


async def test_pipewire_stopping_ends_the_carry_and_is_told(pipewire: Callable[[], None]) -> None:
    told = Told()
    with pytest.RaisesGroup(DeviceError, flatten_subgroups=True):
        async with PipeWireTransportAdapter().opened(SECTION, told.context()) as transport:
            _ = await heard_until(transport, lambda item: stopping(pipewire, item))
    assert Category.STOPPED_WHILE_RUNNING in told.said()


async def test_pipewire_stopping_with_no_cycle_waiting_ends_the_carry(
    halting: tuple[Callable[[], None], Callable[[], None]],
) -> None:
    freeze, kill = halting
    with pytest.RaisesGroup(DeviceError, flatten_subgroups=True):
        async with (
            PipeWireTransportAdapter().opened(SECTION, Told().context()) as transport,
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
        async with PipeWireTransportAdapter().opened(SECTION, told.context()):
            pass
    assert told.said() == [Category.COULD_NOT_START]


async def test_a_graph_at_another_rate_could_not_start(
    serving: Callable[[int], AbstractContextManager[Callable[[], None]]],
) -> None:
    told = Told()
    with serving(44_100), pytest.raises(DeviceError, match="48000"):
        async with PipeWireTransportAdapter().opened(SECTION, told.context()):
            pass
    assert told.said() == [Category.COULD_NOT_START]


@served
async def test_it_says_it_can_be_open_twice_and_cancels_no_echo() -> None:
    async with PipeWireTransportAdapter().opened(SECTION, context()) as transport:
        assert transport.capabilities == replace(NO_CAPABILITIES, overlaps=True)


@served
async def test_it_is_left_while_another_client_still_runs() -> None:
    async with (
        PipeWireTransportAdapter().opened(SECTION, context()),
        PipeWireTransportAdapter().opened(SECTION, context()) as second,
    ):
        assert is_sound(await heard_until(second, is_sound))


@served
async def test_a_discard_while_carrying_leaves_the_sound_coming() -> None:
    async with PipeWireTransportAdapter().opened(SECTION, context()) as transport:
        with anyio.fail_after(10):
            async with aclosing(transport.carry(loud)) as received:
                _ = await anext(received)
                transport.discard()
                while not is_sound(await anext(received)):
                    pass


async def test_pipewire_stopping_while_nothing_is_carried_is_told(pipewire: Callable[[], None]) -> None:
    told = Told()
    async with PipeWireTransportAdapter().opened(SECTION, told.context()):
        pipewire()
        await settled(told, 1)
    assert told.said()[-1] == Category.STOPPED_WHILE_RUNNING


async def silent_then_heard(transport: Transport, change: Callable[[], Awaitable[None]]) -> bool:
    with anyio.fail_after(10):
        async with aclosing(transport.carry(loud)) as received:
            before = [await anext(received) for _ in range(8)]
            await change()
            while not is_sound(await anext(received)):
                pass
    return any(is_sound(item) for item in before)


@served
async def test_a_playback_left_unnamed_follows_the_default_sink(
    create: Callable[[str], Awaitable[None]], choose: Callable[[str, str], Awaitable[None]]
) -> None:
    await create("aican-test-late")
    await choose("sink", "aican-test-sink")
    async with PipeWireTransportAdapter().opened({"capture": "aican-test-late"}, context()) as transport:
        await choose("source", "aican-test-aec-source")
        assert not await silent_then_heard(transport, partial(choose, "sink", "aican-test-late"))


@served
async def test_a_capture_left_unnamed_follows_the_default_source(
    choose: Callable[[str, str], Awaitable[None]], forget: Callable[[str], Awaitable[None]]
) -> None:
    told = Told()
    async with PipeWireTransportAdapter().opened({"playback": "aican-test-sink"}, told.context()):
        await choose("source", "aican-test-aec-source")
        await settled(told, 2)
        await forget("source")
        await settled(told, 3)
    assert told.said() == [Category.RECOVERING, "Ready", Category.RECOVERING]


@served
async def test_a_named_device_is_found_while_it_is_the_default_one(
    choose: Callable[[str, str], Awaitable[None]],
) -> None:
    await choose("sink", "aican-test-sink")
    async with PipeWireTransportAdapter().opened(SECTION, context()) as transport:
        assert is_sound(await heard_until(transport, is_sound))


@served
async def test_defaults_that_cannot_be_followed_are_told(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "setpriv").symlink_to(shutil.which("setpriv") or "")
    monkeypatch.setenv("PATH", str(tmp_path))
    told = Told()
    async with PipeWireTransportAdapter().opened({}, told.context()):
        await settled(told, 3)
    assert [event.problem.message for event in told.events if isinstance(event, Failed)][-1] == (
        "the default devices are no longer followed"
    )
