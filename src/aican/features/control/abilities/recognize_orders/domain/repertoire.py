from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican.features.control.abilities.recognize_orders.domain.standards import running
from aican.features.control.domain.calls import Call
from aican.features.control.domain.values import is_listing

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.features.control.abilities.recognize_orders.domain.standards import Standards
    from aican.features.control.domain.calls import Action


@dataclass(frozen=True, slots=True, kw_only=True)
class Command:
    name: str
    title: str
    action: Action
    parameters: Mapping[str, object]
    orderable: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCommands:
    alias: str
    commands: tuple[Command, ...]
    auto: Mapping[str, bool]
    undo: Mapping[str, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Repertoire:
    tools: tuple[ToolCommands, ...]
    standards: Standards


def takes(command: Command) -> tuple[str, ...]:
    required = command.parameters.get("required")
    return tuple(each for each in required if isinstance(each, str)) if is_listing(required) else ()


def is_direct(tool: ToolCommands, command: Command, standards: Standards) -> bool:
    order = running(standards, command.name)
    by_default = order is not None and order.direct
    return tool.auto.get(command.name, by_default) and command.orderable


def called(command: Command, arguments: Mapping[str, object]) -> Call:
    return Call(action=command.action, parameters=command.parameters, arguments=arguments, instance=None)


def command_named(tool: ToolCommands, name: str) -> Command | None:
    return next((each for each in tool.commands if each.name == name), None)
