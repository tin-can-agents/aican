from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, assert_never

from aican.features.control.abilities.serve_tools.domain.answer import Answer, answer_of, failure
from aican.features.control.domain.calls import Call, Launch, Refused, Start, launch_call

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.features.control.abilities.serve_tools.domain.ports import Instance, Launcher, Starter
    from aican.features.control.domain.ports import Calls, Outcome
    from aican.features.control.domain.sheet import Command


@dataclass(frozen=True, slots=True, kw_only=True)
class Runners:
    calls: Calls
    launcher: Launcher
    starter: Starter
    instance: Instance


async def _launched(launch: Launch | Start, runners: Runners) -> Outcome:
    match launch:
        case Launch():
            return await runners.instance.launch(launch.targets, partial(runners.launcher.launch, launch))
        case Start():
            return await runners.instance.launch(launch.targets, partial(runners.starter.start, launch))
        case _:
            assert_never(launch)


async def _run(command: Command, arguments: Mapping[str, object], runners: Runners) -> Outcome | Refused:
    launch = launch_call(command.action, arguments)
    match launch:
        case None:
            call = Call(action=command.action, parameters=command.input_schema, arguments=arguments, instance=None)
            return await runners.calls.call(call)
        case Refused():
            return launch
        case _:
            return await _launched(launch, runners)


@dataclass(frozen=True, slots=True, kw_only=True)
class ServedTool:
    alias: str
    commands: tuple[Command, ...]
    runners: Runners

    async def call(self, name: str, arguments: Mapping[str, object]) -> Answer:
        command = next((each for each in self.commands if each.name == name), None)
        if command is None:
            return failure(f"{self.alias} has no accepted command {name}")
        outcome = await _run(command, arguments, self.runners)
        return failure(outcome.reason) if isinstance(outcome, Refused) else answer_of(outcome)
