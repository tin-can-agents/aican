from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Final

import pytest

from aican.features.control.abilities.serve_tools.domain.answer import Answer
from aican.features.control.abilities.serve_tools.domain.ports import Instance, Launcher, Starter
from aican.features.control.abilities.serve_tools.implementation.serve_tools import Runners, ServedTool
from aican.features.control.domain.action import Action, DbusMethod, DbusProperty, DesktopLaunch, ProgramLaunch
from aican.features.control.domain.calls import Launch, MethodCall, PropertyRead, PropertyWrite, Start
from aican.features.control.domain.ports import Done, Failed, Outcome
from aican.features.control.domain.sheet import NO_HINTS, NO_INPUT, Command, Json

pytestmark = pytest.mark.anyio

PLAYER: Final = {
    "destination": "org.mpris.MediaPlayer2.vlc",
    "path": "/org/mpris/MediaPlayer2",
    "interface": "org.mpris.MediaPlayer2.Player",
}
SEEK: Final = DbusMethod(**PLAYER, member="Seek", signature="x", returns="")
VOLUME: Final = DbusProperty(**PLAYER, property="Volume", signature="d", operation="get")
SET_VOLUME: Final = DbusProperty(**PLAYER, property="Volume", signature="d", operation="set")
LAUNCH: Final = DesktopLaunch(entry="/usr/share/applications/vlc.desktop", targets="uris")
SEEK_SCHEMA: Final[Mapping[str, Json]] = {
    "type": "object",
    "properties": {"Offset": {"type": "integer"}},
    "required": ["Offset"],
    "additionalProperties": False,
}


PLAYER_LAUNCH: Final = ProgramLaunch(argv=("cvlc", "--control", "dbus"))


def command(name: str, action: Action, schema: Mapping[str, Json]) -> Command:
    return Command(name=name, title=name, description="", input_schema=schema, hints=NO_HINTS, action=action)


COMMANDS: Final = (
    command("Seek", SEEK, SEEK_SCHEMA),
    command("Volume.Get", VOLUME, NO_INPUT),
    command("Volume.Set", SET_VOLUME, NO_INPUT),
    command("launch", LAUNCH, NO_INPUT),
)
DECLARED: Final = (command("launch", PLAYER_LAUNCH, NO_INPUT),)


@dataclass(slots=True)
class Bus:
    answer: Outcome = field(default_factory=lambda: Done(value=None))
    received: list[object] = field(default_factory=list[object])

    async def call(self, call: MethodCall, /) -> Outcome:
        self.received.append(call)
        return self.answer

    async def read(self, read: PropertyRead, /) -> Outcome:
        self.received.append(read)
        return self.answer

    async def write(self, write: PropertyWrite, /) -> Outcome:
        self.received.append(write)
        return self.answer

    async def launch(self, launch: Launch, /) -> Outcome:
        self.received.append(launch)
        return self.answer

    async def start(self, start: Start, /) -> Outcome:
        self.received.append(start)
        return self.answer


@dataclass(slots=True)
class Watched:
    checked: list[tuple[str, ...]] = field(default_factory=list[tuple[str, ...]])

    async def launch(self, targets: tuple[str, ...], start: Callable[[], Awaitable[Outcome]], /) -> Outcome:
        self.checked.append(targets)
        return await start()


def runners_of(bus: Bus, launcher: Launcher, starter: Starter, instance: Instance) -> Runners:
    return Runners(bus=bus, launcher=launcher, starter=starter, instance=instance)


def served(bus: Bus, commands: tuple[Command, ...] = COMMANDS, instance: Instance | None = None) -> ServedTool:
    runners = runners_of(bus, bus, bus, instance or Watched())
    return ServedTool(alias="VLC", commands=commands, runners=runners)


async def test_a_method_is_called_on_the_bus_with_its_arguments() -> None:
    bus = Bus()
    _ = await served(bus).call("Seek", {"Offset": 5})
    assert bus.received == [MethodCall(action=SEEK, values=(5,))]


async def test_a_call_with_nothing_returned_is_done() -> None:
    assert await served(Bus()).call("Seek", {"Offset": 5}) == Answer(text="done", failed=False)


async def test_a_property_is_read_from_the_bus() -> None:
    bus = Bus()
    _ = await served(bus).call("Volume.Get", {})
    assert bus.received == [PropertyRead(action=VOLUME)]


async def test_a_property_is_written_to_the_bus() -> None:
    bus = Bus()
    _ = await served(bus).call("Volume.Set", {"value": 0.5})
    assert bus.received == [PropertyWrite(action=SET_VOLUME, value=0.5)]


async def test_an_application_is_launched_with_its_targets() -> None:
    bus = Bus()
    _ = await served(bus).call("launch", {"targets": ["/home/me/song.ogg"]})
    assert bus.received == [Launch(action=LAUNCH, targets=("/home/me/song.ogg",))]


async def test_a_launch_looks_at_the_running_instance_with_its_targets_first() -> None:
    instance = Watched()
    _ = await served(Bus(), instance=instance).call("launch", {"targets": ["/home/me/song.ogg"]})
    assert instance.checked == [("/home/me/song.ogg",)]


async def test_a_declared_launch_looks_at_the_running_instance_with_its_targets_first() -> None:
    instance = Watched()
    _ = await served(Bus(), DECLARED, instance).call("launch", {"targets": ["/home/me/song.ogg"]})
    assert instance.checked == [("/home/me/song.ogg",)]


async def test_a_declared_launch_starts_its_program_with_its_targets() -> None:
    bus = Bus()
    _ = await served(bus, DECLARED).call("launch", {"targets": ["/home/me/song.ogg"]})
    assert bus.received == [Start(action=PLAYER_LAUNCH, targets=("/home/me/song.ogg",))]


async def test_a_failure_says_why() -> None:
    assert await served(Bus(Failed(reason="not running"))).call("launch", {}) == Answer(text="not running", failed=True)


async def test_a_refused_call_runs_nothing() -> None:
    bus = Bus()
    answer = await served(bus).call("launch", {"targets": ["--sout=file"]})
    assert (answer, bus.received) == (
        Answer(text="'--sout=file' is neither an absolute path nor an absolute URI with its scheme", failed=True),
        [],
    )


async def test_a_command_not_accepted_is_refused() -> None:
    bus = Bus()
    answer = await served(bus, COMMANDS[:1]).call("launch", {})
    assert (answer, bus.received) == (Answer(text="VLC has no accepted command launch", failed=True), [])
