from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, assert_never

from aican.features.control.abilities.recognize_orders.domain.repertoire import (
    called,
    command_named,
    command_running,
    is_direct,
    standard_order,
    takes,
)
from aican.features.control.abilities.recognize_orders.domain.standards import (
    RestoredFrom,
    UndoneBy,
)

if TYPE_CHECKING:
    from aican.features.control.abilities.recognize_orders.domain.repertoire import Command, ToolCommands
    from aican.features.control.abilities.recognize_orders.domain.standards import Standards
    from aican.features.control.domain.calls import Call


@dataclass(frozen=True, slots=True, kw_only=True)
class Inverse:
    call: Call


@dataclass(frozen=True, slots=True, kw_only=True)
class Restoring:
    reading: Call
    writing: Call
    parameter: str


type Undo = Inverse | Restoring


def _inverse(tool: ToolCommands, command: Command | None, standards: Standards) -> Inverse | None:
    if command is None or takes(command) or not is_direct(tool, command, standards):
        return None
    return Inverse(call=called(command, {}))


def _restoring(tool: ToolCommands, command: Command, name: str, parameter: str) -> Restoring | None:
    reading = command_named(tool, name)
    if reading is None or takes(reading) or takes(command) != (parameter,):
        return None
    return Restoring(reading=called(reading, {}), writing=called(command, {}), parameter=parameter)


def _declared(tool: ToolCommands, command: Command, standards: Standards) -> Inverse | None:
    name = tool.undo.get(command.name)
    return None if name is None or takes(command) else _inverse(tool, command_named(tool, name), standards)


def undo_of(tool: ToolCommands, command: Command, standards: Standards) -> Undo | None:
    order = standard_order(tool, command, standards)
    undoing = None if order is None else order.undoing
    match undoing:
        case None:
            return _declared(tool, command, standards)
        case UndoneBy(command=name):
            return _inverse(tool, command_running(tool, name), standards)
        case RestoredFrom(command=name, parameter=parameter):
            return _restoring(tool, command, name, parameter)
        case _:
            assert_never(undoing)


def on_instance(undo: Undo | None, name: str) -> Undo | None:
    match undo:
        case None:
            return None
        case Inverse(call=call):
            return Inverse(call=replace(call, instance=name))
        case Restoring(reading=reading, writing=writing):
            return replace(undo, reading=replace(reading, instance=name), writing=replace(writing, instance=name))
        case _:
            assert_never(undo)


def restored(undo: Restoring, value: object) -> Call:
    return replace(undo.writing, arguments={undo.parameter: value})
