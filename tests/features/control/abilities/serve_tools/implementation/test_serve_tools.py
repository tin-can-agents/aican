from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Final

import pytest

from aican.features.control.abilities.serve_tools.domain.answer import Answer
from aican.features.control.abilities.serve_tools.domain.ports import Instance, Launcher, Starter
from aican.features.control.abilities.serve_tools.implementation.serve_tools import Runners, ServedTool
from aican.features.control.domain.action import DesktopLaunch, ProgramLaunch, document_of
from aican.features.control.domain.calls import Call, Launch, Start
from aican.features.control.domain.ports import Done, Failed, Outcome
from aican.features.control.domain.sheet import NO_HINTS, NO_INPUT, Command, Json

pytestmark = pytest.mark.anyio

SEEK: Final[dict[str, object]] = {"kind": "anything", "member": "Seek"}
LAUNCH: Final = DesktopLaunch(entry="/usr/share/applications/vlc.desktop", targets="uris")
SEEK_SCHEMA: Final[Mapping[str, Json]] = {"type": "object", "required": ["Offset"]}
PLAYER_LAUNCH: Final = ProgramLaunch(argv=("cvlc", "--control", "dbus"))


def command(name: str, action: Mapping[str, object], schema: Mapping[str, Json]) -> Command:
    return Command(name=name, title=name, description="", input_schema=schema, hints=NO_HINTS, action=action)


COMMANDS: Final = (
    command("Seek", SEEK, SEEK_SCHEMA),
    command("launch", document_of(LAUNCH), NO_INPUT),
)
DECLARED: Final = (command("launch", document_of(PLAYER_LAUNCH), NO_INPUT),)


@dataclass(slots=True)
class Running:
    answer: Outcome = field(default_factory=lambda: Done(value=None))
    received: list[object] = field(default_factory=list[object])

    async def call(self, call: Call, /) -> Outcome:
        self.received.append(call)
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


def runners_of(running: Running, launcher: Launcher, starter: Starter, instance: Instance) -> Runners:
    return Runners(calls=running, launcher=launcher, starter=starter, instance=instance)


def served(running: Running, commands: tuple[Command, ...] = COMMANDS, instance: Instance | None = None) -> ServedTool:
    runners = runners_of(running, running, running, instance or Watched())
    return ServedTool(alias="VLC", commands=commands, runners=runners)


async def test_a_command_that_launches_nothing_is_called_with_its_arguments() -> None:
    running = Running()
    _ = await served(running).call("Seek", {"Offset": 5})
    assert running.received == [Call(action=SEEK, parameters=SEEK_SCHEMA, arguments={"Offset": 5}, instance=None)]


async def test_a_call_with_nothing_returned_is_done() -> None:
    assert await served(Running()).call("Seek", {"Offset": 5}) == Answer(text="done", failed=False)


async def test_an_application_is_launched_with_its_targets() -> None:
    running = Running()
    _ = await served(running).call("launch", {"targets": ["/home/me/song.ogg"]})
    assert running.received == [Launch(action=LAUNCH, targets=("/home/me/song.ogg",))]


async def test_a_launch_looks_at_the_running_instance_with_its_targets_first() -> None:
    instance = Watched()
    _ = await served(Running(), instance=instance).call("launch", {"targets": ["/home/me/song.ogg"]})
    assert instance.checked == [("/home/me/song.ogg",)]


async def test_a_declared_launch_looks_at_the_running_instance_with_its_targets_first() -> None:
    instance = Watched()
    _ = await served(Running(), DECLARED, instance).call("launch", {"targets": ["/home/me/song.ogg"]})
    assert instance.checked == [("/home/me/song.ogg",)]


async def test_a_declared_launch_starts_its_program_with_its_targets() -> None:
    running = Running()
    _ = await served(running, DECLARED).call("launch", {"targets": ["/home/me/song.ogg"]})
    assert running.received == [Start(action=PLAYER_LAUNCH, targets=("/home/me/song.ogg",))]


async def test_a_failure_says_why() -> None:
    assert await served(Running(Failed(reason="not running"))).call("launch", {}) == Answer(
        text="not running", failed=True
    )


async def test_a_refused_call_runs_nothing() -> None:
    running = Running()
    answer = await served(running).call("launch", {"targets": ["--sout=file"]})
    assert (answer, running.received) == (
        Answer(text="'--sout=file' is neither an absolute path nor an absolute URI with its scheme", failed=True),
        [],
    )


async def test_a_command_not_accepted_is_refused() -> None:
    running = Running()
    answer = await served(running, COMMANDS[:1]).call("launch", {})
    assert (answer, running.received) == (Answer(text="VLC has no accepted command launch", failed=True), [])
