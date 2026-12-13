import re
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final

from aican.features.control.abilities.recognize_orders.domain.repertoire import (
    called,
    command_running,
    is_direct,
    standard_order,
    takes,
)
from aican.features.control.abilities.recognize_orders.domain.standards import Aim, asked_by, domains_of
from aican.features.control.abilities.recognize_orders.domain.undoing import undo_of

if TYPE_CHECKING:
    from aican.features.control.abilities.recognize_orders.domain.repertoire import Command, Repertoire, ToolCommands
    from aican.features.control.abilities.recognize_orders.domain.standards import Found, Level
    from aican.features.control.abilities.recognize_orders.domain.undoing import Undo
    from aican.features.control.domain.calls import Call

NOT_WORDS: Final = re.compile(r"[\W_]+")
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
RESUME: Final = "resume"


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
    intent: str | None
    call: Call
    undo: Undo | None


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
class Resume:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class NotAnOrder:
    pass


type Recognition = Order | Unrunnable | Unnamed | OnChannel | Resume | NotAnOrder


def words_of(text: str) -> str:
    return " ".join(NOT_WORDS.sub(" ", WORD_START.sub(" ", text)).lower().split())


def level_order(intent: str) -> LevelOrder | None:
    return next((order for order in LEVEL_ORDERS if order.intent == intent), None)


def level_intents() -> frozenset[str]:
    return frozenset(order.intent for order in LEVEL_ORDERS)


def bridge_intents() -> frozenset[str]:
    return level_intents() | {RESUME}


def _by_title(text: str, repertoire: Repertoire) -> Order | None:
    said = words_of(text)
    return next(
        (
            _ordered(tool, command, called(command, {}), repertoire)
            for tool in repertoire.tools
            for command in tool.commands
            if not takes(command)
            and is_direct(tool, command, repertoire.standards)
            and words_of(f"{tool.alias} {command.title}") == said
        ),
        None,
    )


def _ordered(tool: ToolCommands, command: Command, call: Call, repertoire: Repertoire) -> Order:
    order = standard_order(tool, command, repertoire.standards)
    return Order(
        alias=tool.alias,
        command=command.name,
        intent=None if order is None else order.intent,
        call=call,
        undo=undo_of(tool, command, repertoire.standards),
    )


def _level(tool: ToolCommands, command: Command, found: Found) -> Level | None:
    level, declared = found.order.level, tool.orders.get(found.command)
    if level is None or declared is None:
        return level
    scale = level.scale if declared.scale is None else declared.scale
    return next((replace(level, parameter=parameter, scale=scale) for parameter in takes(command)), level)


def _call(command: Command, level: Level | None, intent: Intent) -> Call | str:
    if takes(command) != (() if level is None else (level.parameter,)):
        return f"{intent.tool} does not run {intent.name} as the standard says"
    if level is None:
        return called(command, {})
    heard = dict(intent.slots)
    if level.slot not in heard:
        return f"{level.slot} was not heard"
    return called(command, {level.parameter: heard[level.slot] * level.scale})


def named_order(intent: Intent, alias: str, repertoire: Repertoire) -> Order | Unrunnable:
    def unrunnable(reason: str) -> Unrunnable:
        return Unrunnable(alias=alias, intent=intent.name, reason=reason)

    tool = next((each for each in repertoire.tools if each.alias == alias), None)
    found = asked_by(repertoire.standards, intent.name)
    if tool is None:
        return unrunnable(f"no tool is named {alias}")
    if found is None:
        return unrunnable(f"no standard order is {intent.name}")
    command = command_running(tool, found.command)
    if command is None:
        return unrunnable(f"{tool.alias} has no accepted command {found.command}")
    if not is_direct(tool, command, repertoire.standards):
        return unrunnable(f"{tool.alias} does not run {command.name} directly")
    call = _call(command, _level(tool, command, found), intent)
    return unrunnable(call) if isinstance(call, str) else _ordered(tool, command, call, repertoire)


def _followed_by(tool: ToolCommands, found: Found | None) -> Command | None:
    return None if found is None else command_running(tool, found.command)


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
    if intent.name == RESUME:
        return Resume()
    return _without_a_tool(intent, repertoire)


def _without_a_tool(intent: Intent, repertoire: Repertoire) -> OnChannel | Unnamed | NotAnOrder:
    level = level_order(intent.name)
    if level is not None:
        return OnChannel(intent=intent.name, channel=level.channel, slots=intent.slots)
    if intent.channel is not None:
        return OnChannel(intent=intent.name, channel=intent.channel, slots=intent.slots)
    return _unnamed(intent, repertoire)


def _undoable(tool: ToolCommands, command: Command, repertoire: Repertoire) -> bool:
    direct = is_direct(tool, command, repertoire.standards)
    return direct and undo_of(tool, command, repertoire.standards) is not None


def _followed(found: Found, repertoire: Repertoire) -> bool:
    commands = ((tool, _followed_by(tool, found)) for tool in repertoire.tools)
    return any(command is not None and _undoable(tool, command, repertoire) for tool, command in commands)


def _unnamed(intent: Intent, repertoire: Repertoire) -> Unnamed | NotAnOrder:
    found = asked_by(repertoire.standards, intent.name)
    if found is None or found.order.aim is Aim.NAMED or not _followed(found, repertoire):
        return NotAnOrder()
    return Unnamed(intent=intent.name, slots=intent.slots)


def names_of(repertoire: Repertoire) -> tuple[Named, ...]:
    return tuple(
        Named(
            alias=tool.alias,
            domains=domains_of(repertoire.standards, (*tool.orders, *(command.name for command in tool.commands))),
        )
        for tool in repertoire.tools
    )
