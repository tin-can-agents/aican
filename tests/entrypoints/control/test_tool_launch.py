from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Final

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.events import Event, Ready, Starting, Stopped
from aican_kernel.problems import Problem
from aican_tool_launch import ports, targets

from aican.configuration.settings import ToolCallsSettings, ToolLaunchSettings
from aican.entrypoints.control.tool_calls import tool_calls_of
from aican.entrypoints.control.tool_launch import Launching, launch_adapters, opened_launchers, runnable_with
from aican.features.control.abilities.serve_tools.domain.ports import Refused
from aican.features.control.domain.ports import Done, Failed

pytestmark = pytest.mark.anyio

ACTION: Final[ports.Action] = {"kind": "known"}
ENVIRONMENT: Final = {"OUTPUT": "aican"}


@dataclass(frozen=True, slots=True)
class Launcher:
    outcome: ports.Outcome
    asked: list[ports.Launch] = field(default_factory=list[ports.Launch])

    async def launch(self, launch: ports.Launch, /) -> ports.Outcome:
        self.asked.append(launch)
        return self.outcome


@dataclass(frozen=True, slots=True)
class LauncherAdapter:
    launcher: Launcher

    @property
    def schema(self) -> Schema:
        return {"properties": {}}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    def runs(self, action: ports.Action, /) -> bool:
        return action == ACTION

    def targets(self, _action: ports.Action, arguments: Mapping[str, object], /) -> tuple[str, ...] | targets.Refused:
        return targets.given_targets(arguments)

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ports.ToolLaunch]:
        yield self.launcher


def launching(outcome: ports.Outcome) -> tuple[Launching, Launcher]:
    launcher = Launcher(outcome)
    return Launching(adapter=LauncherAdapter(launcher), launcher=launcher, environment=ENVIRONMENT), launcher


@dataclass(slots=True)
class Published:
    events: list[Event] = field(default_factory=list[Event])

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)


def test_a_launcher_says_what_its_adapter_launches() -> None:
    found, _ = launching(ports.Started())
    assert [found.runs(action) for action in (ACTION, {"kind": "other"})] == [True, False]


def test_a_launcher_takes_the_targets_its_adapter_takes() -> None:
    found, _ = launching(ports.Started())
    assert found.targets(ACTION, {"targets": ["/a.ogg"]}) == ("/a.ogg",)


def test_a_launcher_refuses_the_targets_its_adapter_refuses() -> None:
    found, _ = launching(ports.Started())
    assert found.targets(ACTION, {"mode": 1}) == Refused(reason="not taken: mode")


async def test_a_launch_is_handed_over_with_its_targets_and_its_environment() -> None:
    found, launcher = launching(ports.Started())
    outcome = await found.launch(ACTION, ("/a.ogg",))
    assert (outcome, launcher.asked) == (
        Done(value=None),
        [ports.Launch(action=ACTION, targets=("/a.ogg",), environment=ENVIRONMENT)],
    )


async def test_a_launch_that_fails_says_why() -> None:
    found, _ = launching(ports.Failed(reason="not installed"))
    assert await found.launch(ACTION, ()) == Failed(reason="not installed")


def test_the_adapters_the_settings_list_are_found_in_their_order() -> None:
    assert list(launch_adapters(ToolLaunchSettings(adapters=("setsid", "gio")))) == ["setsid", "gio"]


def test_an_adapter_that_is_not_installed_is_not_found() -> None:
    with pytest.raises(LookupError, match="the tool launch rocket is not an installed adapter"):
        _ = launch_adapters(ToolLaunchSettings(adapters=("rocket",)))


async def test_every_adapter_the_settings_list_is_opened_with_its_lifecycle_told() -> None:
    published = Published()
    async with opened_launchers(ToolLaunchSettings(adapters=("gio",)), ENVIRONMENT, published) as launchers:
        opened = [each.environment for each in launchers]
    assert opened == [ENVIRONMENT]
    assert [type(event) for event in published.events] == [Starting, Ready, Stopped]


def runnable(action: dict[str, object], *launchers: str) -> bool:
    return runnable_with(tool_calls_of(ToolCallsSettings()).values(), ToolLaunchSettings(adapters=launchers))(action)


CALL: Final[dict[str, object]] = {
    "kind": "dbus-method",
    "destination": "org.example.App",
    "path": "/",
    "interface": "org.example.App",
    "member": "Ring",
    "signature": "",
    "returns": "",
}


def test_a_command_the_tool_calls_run_is_runnable() -> None:
    assert runnable(CALL)


def test_a_command_a_launcher_launches_is_runnable() -> None:
    assert runnable({"kind": "program-launch", "argv": ["cvlc"]}, "gio", "setsid")


def test_a_command_no_adapter_runs_is_not_runnable() -> None:
    assert not runnable({"kind": "program-launch", "argv": ["cvlc"]}, "gio")
