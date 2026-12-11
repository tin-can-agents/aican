import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from aican.features.control.abilities.recognize_orders.domain.standards import (
    Aim,
    StandardOrder,
    asked_by,
    domains_of,
    running,
)
from aican.features.control.domain.calls import Call
from aican.features.control.domain.values import is_listing

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.features.control.abilities.recognize_orders.domain.standards import Found, Standards
    from aican.features.control.domain.calls import Action

NOT_WORDS: Final = re.compile(r"[^\w]+")
WORD_START: Final = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


@dataclass(frozen=True, slots=True, kw_only=True)
class LevelOrder:
    intent: str
    channel: str
    louder: bool


VOICE: Final = "voice"
LEVEL_ORDERS: Final = (
    LevelOrder(intent="speak_louder", channel=VOICE, louder=True),
    LevelOrder(intent="speak_softer", channel=VOICE, louder=False),
)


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


@dataclass(frozen=True, slots=True, kw_only=True)
class Repertoire:
    tools: tuple[ToolCommands, ...]
    standards: Standards


@dataclass(frozen=True, slots=True, kw_only=True)
class Named:
    alias: str
    domains: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Intent:
    name: str
    tool: str | None
    channel: str | None
    slots: tuple[tuple[str, float], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    alias: str
    command: str
    call: Call
    undoable: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Unrunnable:
    alias: str
    intent: str
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Unnamed:
    intent: str
    slots: tuple[tuple[str, float], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class OnChannel:
    intent: str
    channel: str
    slots: tuple[tuple[str, float], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class LimitReached:
    intent: str
    channel: str


@dataclass(frozen=True, slots=True, kw_only=True)
class NotAnOrder:
    pass


type Recognition = Order | Unrunnable | Unnamed | OnChannel | NotAnOrder


def words_of(text: str) -> str:
    return " ".join(NOT_WORDS.sub(" ", WORD_START.sub(" ", text)).lower().split())


def level_order(intent: str) -> LevelOrder | None:
    return next((order for order in LEVEL_ORDERS if order.intent == intent), None)


def level_intents() -> frozenset[str]:
    return frozenset(order.intent for order in LEVEL_ORDERS)


def _takes(command: Command) -> tuple[str, ...]:
    required = command.parameters.get("required")
    return tuple(each for each in required if isinstance(each, str)) if is_listing(required) else ()


def is_direct(tool: ToolCommands, command: Command, standards: Standards) -> bool:
    order = running(standards, command.name)
    by_default = order is not None and order.direct
    return tool.auto.get(command.name, by_default) and command.orderable


def _called(command: Command, arguments: Mapping[str, object]) -> Call:
    return Call(action=command.action, parameters=command.parameters, arguments=arguments, instance=None)


def _by_title(text: str, repertoire: Repertoire) -> Order | None:
    said = words_of(text)
    return next(
        (
            _ordered(tool, command, _called(command, {}), running(repertoire.standards, command.name))
            for tool in repertoire.tools
            for command in tool.commands
            if not _takes(command)
            and is_direct(tool, command, repertoire.standards)
            and words_of(f"{tool.alias} {command.title}") == said
        ),
        None,
    )


def _ordered(tool: ToolCommands, command: Command, call: Call, order: StandardOrder | None) -> Order:
    return Order(alias=tool.alias, command=command.name, call=call, undoable=order is not None and order.undoable)


def _call(command: Command, order: StandardOrder, intent: Intent) -> Call | str:
    level = order.level
    if _takes(command) != (() if level is None else (level.parameter,)):
        return f"{intent.tool} does not run {intent.name} as the standard says"
    if level is None:
        return _called(command, {})
    heard = dict(intent.slots)
    if level.slot not in heard:
        return f"{level.slot} was not heard"
    return _called(command, {level.parameter: heard[level.slot] * level.scale})


def _command_named(tool: ToolCommands, name: str) -> Command | None:
    return next((each for each in tool.commands if each.name == name), None)


def named_order(intent: Intent, alias: str, repertoire: Repertoire) -> Order | Unrunnable:
    def unrunnable(reason: str) -> Unrunnable:
        return Unrunnable(alias=alias, intent=intent.name, reason=reason)

    tool = next((each for each in repertoire.tools if each.alias == alias), None)
    found = asked_by(repertoire.standards, intent.name)
    if tool is None:
        return unrunnable(f"no tool is named {alias}")
    if found is None:
        return unrunnable(f"no standard order is {intent.name}")
    command = _command_named(tool, found.command)
    if command is None:
        return unrunnable(f"{tool.alias} has no accepted command {found.command}")
    if not is_direct(tool, command, repertoire.standards):
        return unrunnable(f"{tool.alias} does not run {command.name} directly")
    call = _call(command, found.order, intent)
    return unrunnable(call) if isinstance(call, str) else _ordered(tool, command, call, found.order)


def _followed_by(tool: ToolCommands, found: Found | None) -> Command | None:
    return None if found is None else _command_named(tool, found.command)


def _named(intent: Intent, alias: str, repertoire: Repertoire) -> Order | Unrunnable | NotAnOrder:
    found = asked_by(repertoire.standards, intent.name)
    tool = next((each for each in repertoire.tools if each.alias == alias), None)
    command = None if tool is None else _followed_by(tool, found)
    if tool is not None and command is not None and not is_direct(tool, command, repertoire.standards):
        return NotAnOrder()
    return named_order(intent, alias, repertoire)


def recognized(text: str, intent: Intent | None, repertoire: Repertoire) -> Recognition:
    titled = _by_title(text, repertoire)
    if titled is not None:
        return titled
    if intent is None:
        return NotAnOrder()
    if intent.tool is not None:
        return _named(intent, intent.tool, repertoire)
    level = level_order(intent.name)
    if level is not None:
        return OnChannel(intent=intent.name, channel=level.channel, slots=intent.slots)
    if intent.channel is not None:
        return OnChannel(intent=intent.name, channel=intent.channel, slots=intent.slots)
    return _unnamed(intent, repertoire)


def _followed(found: Found, repertoire: Repertoire) -> bool:
    commands = ((tool, _followed_by(tool, found)) for tool in repertoire.tools)
    return any(command is not None and is_direct(tool, command, repertoire.standards) for tool, command in commands)


def _unnamed(intent: Intent, repertoire: Repertoire) -> Unnamed | NotAnOrder:
    found = asked_by(repertoire.standards, intent.name)
    if found is None or found.order.aim is Aim.NAMED or not _followed(found, repertoire):
        return NotAnOrder()
    return Unnamed(intent=intent.name, slots=intent.slots)


def names_of(repertoire: Repertoire) -> tuple[Named, ...]:
    return tuple(
        Named(
            alias=tool.alias,
            domains=domains_of(repertoire.standards, tuple(command.name for command in tool.commands)),
        )
        for tool in repertoire.tools
    )
