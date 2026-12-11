from dataclasses import dataclass, field
from typing import Final

import pytest
from aican_kernel.events import Event, Ready, Starting, Stopped
from aican_tool_call import ports

from aican.configuration.settings import ToolCallsSettings
from aican.entrypoints.control.tool_calls import Carrier, Carriers, opened_tool_calls, tool_calls_of

pytestmark = pytest.mark.anyio

DONE: Final = ports.Done(value=None)
PROGRAM: Final[ports.Action] = {"kind": "argv", "argv": ["/usr/bin/true"]}
TOOL: Final[ports.Action] = {"kind": "mcp-tool", "name": "start", "command": "chrono", "args": []}
NO_APPLICATION: Final = ports.Failed(reason="no adapter of the tool calls knows whether an application runs")
NOBODY: Final = ports.Failed(reason="no adapter of the tool calls runs this command")


@dataclass(slots=True)
class Programs:
    asked: list[ports.Call] = field(default_factory=list[ports.Call])

    async def call(self, call: ports.Call, /) -> ports.Outcome:
        self.asked.append(call)
        return DONE


@dataclass(slots=True)
class Applications(Programs):
    async def presence(self, _actions: tuple[ports.Action, ...], /) -> ports.Presence | ports.Failed:
        return ports.Presence(name="vlc", running=True, strays=())

    async def taken(self, name: str, /) -> ports.Outcome:
        return ports.Done(value=name)

    async def open_targets(
        self, _actions: tuple[ports.Action, ...], _targets: tuple[str, ...], /
    ) -> ports.Outcome | ports.NoOpening:
        return ports.NoOpening()


@dataclass(slots=True)
class Published:
    events: list[Event] = field(default_factory=list[Event])

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)


def carrier(calls: ports.ToolCalls, runs: ports.Action) -> Carrier:
    return Carrier(runs=lambda action: action == runs, calls=calls)


def call(action: ports.Action) -> ports.Call:
    return ports.Call(action=action, parameters={}, arguments={}, instance=None)


async def test_a_command_is_run_by_the_adapter_that_runs_it() -> None:
    programs, servers = Programs(), Programs()
    _ = await Carriers((carrier(programs, PROGRAM), carrier(servers, TOOL))).call(call(TOOL))
    assert (programs.asked, servers.asked) == ([], [call(TOOL)])


async def test_the_first_adapter_that_runs_a_command_is_the_only_one_to_run_it() -> None:
    first, second = Programs(), Programs()
    _ = await Carriers((carrier(first, PROGRAM), carrier(second, PROGRAM))).call(call(PROGRAM))
    assert (first.asked, second.asked) == ([call(PROGRAM)], [])


async def test_a_command_no_adapter_runs_fails() -> None:
    assert await Carriers((carrier(Programs(), PROGRAM),)).call(call(TOOL)) == NOBODY


async def asked_of(carriers: Carriers) -> tuple[object, ...]:
    return await carriers.presence(()), await carriers.taken("vlc"), await carriers.open_targets((), ())


async def test_the_adapter_that_knows_applications_answers_for_them() -> None:
    assert await asked_of(Carriers((carrier(Programs(), PROGRAM), carrier(Applications(), TOOL)))) == (
        ports.Presence(name="vlc", running=True, strays=()),
        ports.Done(value="vlc"),
        ports.NoOpening(),
    )


async def test_without_an_adapter_that_knows_applications_none_is_known() -> None:
    assert await asked_of(Carriers((carrier(Programs(), PROGRAM),))) == (NO_APPLICATION,) * 3


async def test_an_adapter_that_runs_an_accepted_command_is_opened_with_its_lifecycle_told() -> None:
    published = Published()
    async with opened_tool_calls(ToolCallsSettings(), (PROGRAM,), published) as calls:
        outcome = await calls.call(call(PROGRAM))
    assert (outcome, [type(event) for event in published.events]) == (DONE, [Starting, Ready, Stopped])


async def test_an_adapter_that_runs_no_accepted_command_is_not_opened() -> None:
    published = Published()
    async with opened_tool_calls(ToolCallsSettings(), (), published) as calls:
        assert (await calls.call(call(PROGRAM)), published.events) == (NOBODY, [])


def test_the_adapters_are_those_the_settings_list() -> None:
    assert list(tool_calls_of(ToolCallsSettings(adapters=("argv", "dbus")))) == ["argv", "dbus"]


def test_an_adapter_that_is_not_installed_is_not_found() -> None:
    with pytest.raises(LookupError, match="the tool calls rocket is not an installed adapter"):
        _ = tool_calls_of(ToolCallsSettings(adapters=("rocket",)))
