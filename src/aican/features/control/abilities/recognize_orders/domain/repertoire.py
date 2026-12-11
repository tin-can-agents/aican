from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican.features.control.abilities.recognize_orders.domain.standards import running
from aican.features.control.domain.calls import Call
from aican.features.control.domain.values import is_listing

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.features.control.abilities.recognize_orders.domain.standards import StandardOrder, Standards
    from aican.features.control.domain.calls import Action


@dataclass(frozen=True, slots=True, kw_only=True)
class Command:
    name: str
    title: str
    action: Action
    parameters: Mapping[str, object]
    orderable: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Declared:
    command: str
    scale: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCommands:
    alias: str
    commands: tuple[Command, ...]
    auto: Mapping[str, bool]
    undo: Mapping[str, str]
    orders: Mapping[str, Declared]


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


def command_running(tool: ToolCommands, standard_command: str) -> Command | None:
    declared = tool.orders.get(standard_command)
    return command_named(tool, standard_command if declared is None else declared.command)


def standard_command(tool: ToolCommands, command: Command) -> str:
    declared = (name for name, order in tool.orders.items() if order.command == command.name)
    return next(declared, command.name)


def standard_order(tool: ToolCommands, command: Command, standards: Standards) -> StandardOrder | None:
    return running(standards, standard_command(tool, command))
