from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, assert_never

from aican.features.control.abilities.serve_tools.domain.answer import Answer, answer_of, failure
from aican.features.control.domain.calls import (
    Launch,
    MethodCall,
    PropertyRead,
    PropertyWrite,
    Refused,
    Start,
    call_of,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.features.control.abilities.serve_tools.domain.ports import Instance, Launcher, Starter
    from aican.features.control.domain.calls import Call
    from aican.features.control.domain.ports import Bus, Outcome
    from aican.features.control.domain.sheet import Command


@dataclass(frozen=True, slots=True, kw_only=True)
class Runners:
    bus: Bus
    launcher: Launcher
    starter: Starter
    instance: Instance


async def _run(call: Call, runners: Runners) -> Outcome:
    match call:
        case MethodCall():
            return await runners.bus.call(call)
        case PropertyRead():
            return await runners.bus.read(call)
        case PropertyWrite():
            return await runners.bus.write(call)
        case Launch():
            return await runners.instance.launch(call.targets, partial(runners.launcher.launch, call))
        case Start():
            return await runners.instance.launch(call.targets, partial(runners.starter.start, call))
        case _:
            assert_never(call)


@dataclass(frozen=True, slots=True, kw_only=True)
class ServedTool:
    alias: str
    commands: tuple[Command, ...]
    runners: Runners

    async def call(self, name: str, arguments: Mapping[str, object]) -> Answer:
        command = next((each for each in self.commands if each.name == name), None)
        if command is None:
            return failure(f"{self.alias} has no accepted command {name}")
        call = call_of(command.action, command.input_schema, arguments)
        if isinstance(call, Refused):
            return failure(call.reason)
        return answer_of(await _run(call, self.runners))
