from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from aican_kernel.adapter import Context
from aican_kernel.events import Event, Failed
from aican_kernel.problems import Category
from aican_testing.session_bus import running_bus
from aican_tool_watch_dbus.implementation.dbus.engine import opened_watch, signal_handler
from anyio.abc import Process
from dbus_fast import Message, MessageType, Variant
from dbus_fast.aio import MessageBus

pytestmark = pytest.mark.anyio

PLAYER: Final = "org.mpris.MediaPlayer2.player"
PATH: Final = "/org/mpris/MediaPlayer2"
PROPERTIES: Final = "org.freedesktop.DBus.Properties"
INTERFACE: Final = "org.mpris.MediaPlayer2.Player"
PATIENCE: Final = 5.0


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def stoppable_bus(tmp_path: Path) -> AsyncIterator[tuple[str, Process]]:
    async with running_bus(tmp_path) as running:
        yield running


@pytest.fixture
def bus(stoppable_bus: tuple[str, Process]) -> str:
    return stoppable_bus[0]


@dataclass(frozen=True, slots=True)
class Activity:
    interface: str = INTERFACE
    member: str = "PlaybackStatus"


@dataclass(frozen=True, slots=True)
class Read:
    name: str
    fresh: bool
    path: str = PATH
    activity: Activity = field(default_factory=Activity)


@dataclass(slots=True)
class Watching:
    told: list[str] = field(default_factory=list[str])

    def destinations(self) -> tuple[str, ...]:
        return (PLAYER,)

    def activities(self) -> tuple[Activity, ...]:
        return (Activity(),)

    def watches(self, name: str, /) -> bool:
        return name == PLAYER

    def owner_changed(self, name: str, owner: str, /, *, fresh: bool) -> tuple[Read, ...]:
        self.told.append(f"{name} {'owned' if owner else 'gone'} fresh={fresh}")
        return (Read(name=name, fresh=fresh),) if owner else ()

    def status_read(self, name: str, status: str, /, *, fresh: bool) -> None:
        self.told.append(f"{name} read {status} fresh={fresh}")

    def status_changed(self, _owner: str, path: str, interface: str, status: str, /) -> None:
        self.told.append(f"{path} {interface} changed to {status}")


@dataclass(slots=True)
class Published:
    events: list[Event] = field(default_factory=list[Event])

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)

    def failures(self) -> list[Category]:
        return [event.problem.category for event in self.events if isinstance(event, Failed)]


def context(published: Published) -> Context:
    return Context(brick="tool_watch", clock=anyio.current_time, publish=published, section=dict)


@dataclass(slots=True)
class Player:
    status: str | None

    def answer(self, message: Message) -> Message | None:
        if message.message_type is not MessageType.METHOD_CALL or message.member != "Get":
            return None
        if self.status is None:
            return Message.new_error(message, "org.freedesktop.DBus.Error.UnknownProperty", "no status")
        return Message.new_method_return(message, "v", [Variant("s", self.status)])


async def served(address: str, player: Player) -> MessageBus:
    service = await MessageBus(bus_address=address).connect()
    service.add_message_handler(player.answer)
    _ = await service.request_name(PLAYER)
    return service


async def emitted(service: MessageBus, member: str, status: str, interface: str = INTERFACE) -> None:
    send = cast("Callable[[MessageBus, Message], Awaitable[object]]", MessageBus.send)
    body: list[object] = [interface, {member: Variant("s", status)}, []]
    _ = await send(service, Message.new_signal(PATH, PROPERTIES, "PropertiesChanged", "sa{sv}as", body))


async def polled(condition: Callable[[], bool]) -> None:
    if condition():
        return
    await anyio.sleep(0.01)
    await polled(condition)


async def until(watching: Watching, told: str) -> None:
    with anyio.fail_after(PATIENCE):
        await polled(lambda: told in watching.told)


@asynccontextmanager
async def watched(address: str) -> AsyncGenerator[Watching]:
    watching = Watching()
    async with opened_watch(address, context(Published())) as watch, anyio.create_task_group() as tasks:
        await tasks.start(watch.serve, watching)
        yield watching
        tasks.cancel_scope.cancel()


async def test_a_player_already_there_is_told_and_its_status_read(bus: str) -> None:
    service = await served(bus, Player("Playing"))
    async with watched(bus) as watching:
        await until(watching, f"{PLAYER} read Playing fresh=False")
    service.disconnect()
    assert watching.told[0] == f"{PLAYER} owned fresh=False"


async def test_a_player_that_starts_while_watched_is_fresh(bus: str) -> None:
    async with watched(bus) as watching:
        service = await served(bus, Player("Playing"))
        await until(watching, f"{PLAYER} read Playing fresh=True")
    service.disconnect()


async def test_a_change_of_the_status_is_told(bus: str) -> None:
    service = await served(bus, Player("Paused"))
    async with watched(bus) as watching:
        await until(watching, f"{PLAYER} read Paused fresh=False")
        await emitted(service, "PlaybackStatus", "Playing")
        await until(watching, f"{PATH} {INTERFACE} changed to Playing")
    service.disconnect()


async def test_a_change_of_another_interface_or_property_is_ignored(bus: str) -> None:
    service = await served(bus, Player("Paused"))
    async with watched(bus) as watching:
        await until(watching, f"{PLAYER} read Paused fresh=False")
        await emitted(service, "PlaybackStatus", "Playing", "org.example.Other")
        await emitted(service, "Volume", "Loud")
        await emitted(service, "PlaybackStatus", "Stopped")
        await until(watching, f"{PATH} {INTERFACE} changed to Stopped")
    service.disconnect()
    assert len([told for told in watching.told if "changed" in told]) == 1


async def test_a_player_that_leaves_is_told_gone(bus: str) -> None:
    service = await served(bus, Player("Playing"))
    async with watched(bus) as watching:
        await until(watching, f"{PLAYER} read Playing fresh=False")
        service.disconnect()
        await until(watching, f"{PLAYER} gone fresh=True")


async def test_a_status_that_cannot_be_read_is_not_told(bus: str, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    service = await served(bus, Player(None))
    async with watched(bus) as watching:
        with anyio.fail_after(PATIENCE):
            await polled(lambda: "refused" in caplog.text)
    service.disconnect()
    assert watching.told == [f"{PLAYER} owned fresh=False"]


def test_a_signal_the_watch_did_not_ask_for_changes_nothing() -> None:
    sending, receiving = anyio.create_memory_object_stream[tuple[str, str]](1)
    watching = Watching()
    signal_handler(watching, sending)(Message.new_signal("/", "org.example.Other", "Changed"))
    sending.close()
    receiving.close()
    assert watching.told == []


async def test_a_bus_that_goes_away_is_told_as_a_failure(
    stoppable_bus: tuple[str, Process], caplog: pytest.LogCaptureFixture
) -> None:
    address, daemon = stoppable_bus
    published = Published()
    async with opened_watch(address, context(published)) as watch, anyio.create_task_group() as tasks:
        await tasks.start(watch.serve, Watching())
        daemon.terminate()
        _ = await daemon.wait()
    assert "watched tools: off, the session bus went away" in caplog.text
    assert published.failures() == [Category.STOPPED_WHILE_RUNNING]
