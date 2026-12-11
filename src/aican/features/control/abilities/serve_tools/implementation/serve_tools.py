from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from aican.features.control.abilities.serve_tools.domain.answer import Answer, answer_of, failure
from aican.features.control.abilities.serve_tools.domain.ports import Refused
from aican.features.control.domain.calls import Call

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.features.control.abilities.serve_tools.domain.ports import Instance, Launcher
    from aican.features.control.domain.ports import Calls, Outcome
    from aican.features.control.domain.sheet import Command


@dataclass(frozen=True, slots=True, kw_only=True)
class Runners:
    calls: Calls
    launchers: tuple[Launcher, ...]
    instance: Instance


async def _launched(
    launcher: Launcher, command: Command, arguments: Mapping[str, object], instance: Instance
) -> Outcome | Refused:
    targets = launcher.targets(command.action, arguments)
    if isinstance(targets, Refused):
        return targets
    return await instance.launch(targets, partial(launcher.launch, command.action, targets))


async def _run(command: Command, arguments: Mapping[str, object], runners: Runners) -> Outcome | Refused:
    launcher = next((each for each in runners.launchers if each.runs(command.action)), None)
    if launcher is not None:
        return await _launched(launcher, command, arguments, runners.instance)
    call = Call(action=command.action, parameters=command.input_schema, arguments=arguments, instance=None)
    return await runners.calls.call(call)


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
