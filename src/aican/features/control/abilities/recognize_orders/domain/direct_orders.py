import re
from dataclasses import dataclass
from enum import Enum
from typing import Final

from aican.features.control.domain.action import Action, DbusMethod, DbusProperty
from aican.features.control.domain.calls import MethodCall, PropertyWrite

NOT_WORDS: Final = re.compile(r"[^\w]+")
WORD_START: Final = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


@dataclass(frozen=True, slots=True, kw_only=True)
class Level:
    slot: str
    scale: float


class Aim(Enum):
    NAMED = "named"
    EVERY_ACTIVE = "every active"
    PAUSED_BY_THE_BRIDGE = "paused by the bridge"
    LATEST_ACTIVE = "latest active"


@dataclass(frozen=True, slots=True, kw_only=True)
class StandardOrder:
    intent: str | None
    command: str
    undoable: bool
    direct: bool
    level: Level | None
    aim: Aim


@dataclass(frozen=True, slots=True, kw_only=True)
class Standard:
    interface: str
    domain: str
    orders: tuple[StandardOrder, ...]


STANDARDS: Final = (
    Standard(
        interface="org.mpris.MediaPlayer2.Player",
        domain="media_player",
        orders=(
            StandardOrder(
                intent="HassMediaPause", command="Pause", undoable=True, direct=True, level=None, aim=Aim.EVERY_ACTIVE
            ),
            StandardOrder(
                intent="HassMediaUnpause",
                command="Play",
                undoable=True,
                direct=True,
                level=None,
                aim=Aim.PAUSED_BY_THE_BRIDGE,
            ),
            StandardOrder(intent=None, command="PlayPause", undoable=True, direct=True, level=None, aim=Aim.NAMED),
            StandardOrder(
                intent="HassMediaNext", command="Next", undoable=True, direct=True, level=None, aim=Aim.LATEST_ACTIVE
            ),
            StandardOrder(
                intent="HassMediaPrevious",
                command="Previous",
                undoable=True,
                direct=True,
                level=None,
                aim=Aim.LATEST_ACTIVE,
            ),
            StandardOrder(
                intent="HassSetVolume",
                command="Volume.Set",
                undoable=True,
                direct=True,
                level=Level(slot="volume_level", scale=0.01),
                aim=Aim.LATEST_ACTIVE,
            ),
            StandardOrder(intent="stop", command="Stop", undoable=False, direct=True, level=None, aim=Aim.NAMED),
        ),
    ),
    Standard(
        interface="org.mpris.MediaPlayer2",
        domain="media_player",
        orders=(StandardOrder(intent="quit", command="Quit", undoable=False, direct=False, level=None, aim=Aim.NAMED),),
    ),
)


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


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCommands:
    alias: str
    commands: tuple[Command, ...]
    declared_direct: frozenset[str]
    removed_direct: frozenset[str]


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
    call: MethodCall | PropertyWrite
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


def _standard_orders() -> dict[str | None, tuple[Standard, StandardOrder]]:
    return {order.intent: (standard, order) for standard in STANDARDS for order in standard.orders if order.intent}


def level_order(intent: str) -> LevelOrder | None:
    return next((order for order in LEVEL_ORDERS if order.intent == intent), None)


def level_intents() -> frozenset[str]:
    return frozenset(order.intent for order in LEVEL_ORDERS)


def standard_order(intent: str) -> StandardOrder | None:
    found = _standard_orders().get(intent)
    return None if found is None else found[1]


def standard_intent(command: str) -> str | None:
    return next(
        (
            order.intent
            for standard in STANDARDS
            for order in standard.orders
            if f"{standard.interface}.{order.command}" == command
        ),
        None,
    )


def _undoable(name: str) -> bool:
    return any(
        f"{standard.interface}.{order.command}" == name and order.undoable
        for standard in STANDARDS
        for order in standard.orders
    )


def _direct_by_default(name: str) -> bool:
    return any(
        f"{standard.interface}.{order.command}" == name and order.direct
        for standard in STANDARDS
        for order in standard.orders
    )


def _reads(action: Action) -> bool:
    return isinstance(action, DbusMethod) and bool(action.returns)


def is_direct(tool: ToolCommands, command: Command) -> bool:
    chosen = _direct_by_default(command.name) or command.name in tool.declared_direct
    return chosen and command.name not in tool.removed_direct and not _reads(command.action)


def _by_title(text: str, tools: tuple[ToolCommands, ...]) -> Order | None:
    said = words_of(text)
    return next(
        (
            Order(
                alias=tool.alias,
                command=command.name,
                call=MethodCall(action=command.action, values=()),
                undoable=_undoable(command.name),
            )
            for tool in tools
            for command in tool.commands
            if isinstance(command.action, DbusMethod)
            and not command.action.signature
            and is_direct(tool, command)
            and words_of(f"{tool.alias} {command.title}") == said
        ),
        None,
    )


def _call(action: Action, order: StandardOrder, intent: Intent) -> MethodCall | PropertyWrite | str:
    match action, order.level:
        case DbusMethod(), None:
            return MethodCall(action=action, values=())
        case DbusProperty(), Level(slot=slot, scale=scale):
            heard = dict(intent.slots)
            if slot not in heard:
                return f"{slot} was not heard"
            return PropertyWrite(action=action, value=heard[slot] * scale)
        case _:
            return f"{intent.tool} does not run {intent.name} as the standard says"


def named_order(intent: Intent, alias: str, tools: tuple[ToolCommands, ...]) -> Order | Unrunnable:
    def unrunnable(reason: str) -> Unrunnable:
        return Unrunnable(alias=alias, intent=intent.name, reason=reason)

    tool = next((each for each in tools if each.alias == alias), None)
    standard = _standard_orders().get(intent.name)
    if tool is None:
        return unrunnable(f"no tool is named {alias}")
    if standard is None:
        return unrunnable(f"no standard order is {intent.name}")
    interface, order = standard
    name = f"{interface.interface}.{order.command}"
    command = next((each for each in tool.commands if each.name == name), None)
    if command is None:
        return unrunnable(f"{tool.alias} has no accepted command {name}")
    if not is_direct(tool, command):
        return unrunnable(f"{tool.alias} does not run {name} directly")
    call = _call(command.action, order, intent)
    if isinstance(call, str):
        return unrunnable(call)
    return Order(alias=tool.alias, command=name, call=call, undoable=order.undoable)


def _standard_command(intent: str, tool: ToolCommands) -> Command | None:
    found = _standard_orders().get(intent)
    if found is None:
        return None
    standard, order = found
    name = f"{standard.interface}.{order.command}"
    return next((each for each in tool.commands if each.name == name), None)


def _named(intent: Intent, alias: str, tools: tuple[ToolCommands, ...]) -> Order | Unrunnable | NotAnOrder:
    tool = next((each for each in tools if each.alias == alias), None)
    command = None if tool is None else _standard_command(intent.name, tool)
    if tool is not None and command is not None and not is_direct(tool, command):
        return NotAnOrder()
    return named_order(intent, alias, tools)


def recognized(text: str, intent: Intent | None, tools: tuple[ToolCommands, ...]) -> Recognition:
    titled = _by_title(text, tools)
    if titled is not None:
        return titled
    if intent is None:
        return NotAnOrder()
    if intent.tool is not None:
        return _named(intent, intent.tool, tools)
    level = level_order(intent.name)
    if level is not None:
        return OnChannel(intent=intent.name, channel=level.channel, slots=intent.slots)
    if intent.channel is not None:
        return OnChannel(intent=intent.name, channel=intent.channel, slots=intent.slots)
    return _unnamed(intent, tools)


def _followed(intent: str, tools: tuple[ToolCommands, ...]) -> bool:
    found = ((tool, _standard_command(intent, tool)) for tool in tools)
    return any(command is not None and is_direct(tool, command) for tool, command in found)


def _unnamed(intent: Intent, tools: tuple[ToolCommands, ...]) -> Unnamed | NotAnOrder:
    found = _standard_orders().get(intent.name)
    if found is None:
        return NotAnOrder()
    _, order = found
    if order.aim is Aim.NAMED or not _followed(intent.name, tools):
        return NotAnOrder()
    return Unnamed(intent=intent.name, slots=intent.slots)


def _domains(tool: ToolCommands) -> tuple[str, ...]:
    interfaces = {command.name.rpartition(".")[0] for command in tool.commands}
    return tuple(dict.fromkeys(standard.domain for standard in STANDARDS if standard.interface in interfaces))


def names_of(tools: tuple[ToolCommands, ...]) -> tuple[Named, ...]:
    return tuple(Named(alias=tool.alias, domains=_domains(tool)) for tool in tools)


def standard_domains() -> dict[str, str]:
    return {order.intent: standard.domain for standard in STANDARDS for order in standard.orders if order.intent}
