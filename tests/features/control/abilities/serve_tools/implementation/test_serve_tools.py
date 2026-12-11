from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Final

import pytest

from aican.features.control.abilities.serve_tools.domain.answer import Answer
from aican.features.control.abilities.serve_tools.domain.ports import Instance, Launcher, Refused
from aican.features.control.abilities.serve_tools.implementation.serve_tools import Runners, ServedTool
from aican.features.control.domain.calls import Action, Call
from aican.features.control.domain.ports import Done, Failed, Outcome
from aican.features.control.domain.sheet import NO_HINTS, NO_INPUT, Command, Json

pytestmark = pytest.mark.anyio

SEEK: Final[dict[str, object]] = {"kind": "anything", "member": "Seek"}
LAUNCH: Final[dict[str, object]] = {"kind": "a launch"}
SEEK_SCHEMA: Final[Mapping[str, Json]] = {"type": "object", "required": ["Offset"]}


def command(name: str, action: Mapping[str, object], schema: Mapping[str, Json]) -> Command:
    return Command(name=name, title=name, description="", input_schema=schema, hints=NO_HINTS, action=action)


COMMANDS: Final = (command("Seek", SEEK, SEEK_SCHEMA), command("launch", LAUNCH, NO_INPUT))


@dataclass(slots=True)
class Running:
    answer: Outcome = field(default_factory=lambda: Done(value=None))
    received: list[object] = field(default_factory=list[object])

    async def call(self, call: Call, /) -> Outcome:
        self.received.append(call)
        return self.answer


@dataclass(slots=True)
class Launching:
    action: Action = field(default_factory=lambda: LAUNCH)
    refusal: Refused | None = None
    started: list[tuple[Action, tuple[str, ...]]] = field(default_factory=list[tuple[Action, tuple[str, ...]]])

    def runs(self, action: Action, /) -> bool:
        return action == self.action

    def targets(self, _action: Action, arguments: Mapping[str, object], /) -> tuple[str, ...] | Refused:
        return self.refusal or tuple(map(str, arguments))

    async def launch(self, action: Action, targets: tuple[str, ...], /) -> Outcome:
        self.started.append((action, targets))
        return Done(value=None)


@dataclass(slots=True)
class Watched:
    checked: list[tuple[str, ...]] = field(default_factory=list[tuple[str, ...]])

    async def launch(self, targets: tuple[str, ...], start: Callable[[], Awaitable[Outcome]], /) -> Outcome:
        self.checked.append(targets)
        return await start()


def served(
    running: Running, *launchers: Launcher, instance: Instance | None = None, commands: tuple[Command, ...] = COMMANDS
) -> ServedTool:
    runners = Runners(calls=running, launchers=launchers, instance=instance or Watched())
    return ServedTool(alias="VLC", commands=commands, runners=runners)


async def test_a_command_that_launches_nothing_is_called_with_its_arguments() -> None:
    running = Running()
    _ = await served(running).call("Seek", {"Offset": 5})
    assert running.received == [Call(action=SEEK, parameters=SEEK_SCHEMA, arguments={"Offset": 5}, instance=None)]


async def test_a_call_with_nothing_returned_is_done() -> None:
    assert await served(Running()).call("Seek", {"Offset": 5}) == Answer(text="done", failed=False)


async def test_a_launch_starts_the_tool_with_its_targets() -> None:
    launcher = Launching()
    _ = await served(Running(), launcher).call("launch", {"/a.ogg": 1})
    assert launcher.started == [(LAUNCH, ("/a.ogg",))]


async def test_a_launch_looks_at_the_running_instance_with_its_targets_first() -> None:
    instance = Watched()
    _ = await served(Running(), Launching(), instance=instance).call("launch", {"/a.ogg": 1})
    assert instance.checked == [("/a.ogg",)]


async def test_the_first_launcher_that_runs_the_command_starts_it() -> None:
    other, first, second = Launching(action=SEEK), Launching(), Launching()
    _ = await served(Running(), other, first, second).call("launch", {})
    assert [len(each.started) for each in (other, first, second)] == [0, 1, 0]


async def test_a_launch_that_is_refused_starts_nothing_and_says_why() -> None:
    launcher, instance = Launching(refusal=Refused(reason="not taken: sout")), Watched()
    answer = await served(Running(), launcher, instance=instance).call("launch", {"sout": 1})
    assert (answer, launcher.started, instance.checked) == (Answer(text="not taken: sout", failed=True), [], [])


async def test_a_launch_is_no_call() -> None:
    running = Running()
    _ = await served(running, Launching()).call("launch", {})
    assert running.received == []


async def test_a_failure_says_why() -> None:
    running = Running(Failed(reason="not running"))
    assert await served(running).call("Seek", {"Offset": 5}) == Answer(text="not running", failed=True)


async def test_a_command_not_accepted_is_refused() -> None:
    running = Running()
    answer = await served(running, Launching(), commands=COMMANDS[:1]).call("launch", {})
    assert (answer, running.received) == (Answer(text="VLC has no accepted command launch", failed=True), [])
