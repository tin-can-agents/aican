from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Aim,
    Intent,
    Order,
    ToolCommands,
    Unnamed,
    Unrunnable,
    named_order,
    standard_intent,
    standard_order,
)

if TYPE_CHECKING:
    from aican.features.control.domain.running import Running


@dataclass(frozen=True, slots=True, kw_only=True)
class Aimed:
    orders: tuple[Order, ...]
    refusals: tuple[Unrunnable, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Unaimed:
    intent: str
    reason: str


def _aim(intent: str | None) -> Aim:
    order = standard_order(intent)
    return Aim.NAMED if order is None else order.aim


def _latest(active: tuple[Running, ...]) -> tuple[Running, ...] | str:
    ranked = tuple((each.rank, each) for each in active if each.rank is not None)
    if len(active) == 1:
        return active
    if not ranked:
        aliases = ", ".join(each.alias for each in active)
        return f"several tools are active, none started since the bridge watches: {aliases}"
    return (max(ranked, key=lambda pair: pair[0])[1],)


def _targets(aim: Aim, running: tuple[Running, ...], paused: frozenset[str]) -> tuple[Running, ...] | str:
    active = tuple(each for each in running if each.active)
    match aim:
        case Aim.EVERY_ACTIVE:
            return active or "no tool is active"
        case Aim.PAUSED_BY_THE_BRIDGE:
            resumed = tuple(each for each in running if each.name in paused and not each.active)
            return resumed or "the bridge paused no tool that is still paused"
        case Aim.LATEST_ACTIVE:
            return _latest(active) if active else "no tool is active"
        case _:
            return "this order needs the name of a tool"


def _on(order: Order, name: str) -> Order:
    return replace(order, call=replace(order.call, action=replace(order.call.action, destination=name)))


def aimed(
    unnamed: Unnamed, running: tuple[Running, ...], paused: frozenset[str], tools: tuple[ToolCommands, ...]
) -> Aimed | Unaimed:
    return aimed_as(unnamed, _aim(unnamed.intent), running, paused, tools)


def aimed_as(
    unnamed: Unnamed, aim: Aim, running: tuple[Running, ...], paused: frozenset[str], tools: tuple[ToolCommands, ...]
) -> Aimed | Unaimed:
    targets = _targets(aim, running, paused)
    if isinstance(targets, str):
        return Unaimed(intent=unnamed.intent, reason=targets)
    intent = Intent(channel=None, name=unnamed.intent, tool=None, slots=unnamed.slots)
    found = tuple((target, named_order(intent, target.alias, tools)) for target in targets)
    return Aimed(
        orders=tuple(_on(order, target.name) for target, order in found if isinstance(order, Order)),
        refusals=tuple(order for _, order in found if isinstance(order, Unrunnable)),
    )


def remembered(unnamed: Unnamed, paused: frozenset[str], done: frozenset[str]) -> frozenset[str]:
    return remembered_as(_aim(unnamed.intent), paused, done)


def remembered_as(aim: Aim, paused: frozenset[str], done: frozenset[str]) -> frozenset[str]:
    match aim:
        case Aim.EVERY_ACTIVE:
            return paused | done
        case Aim.PAUSED_BY_THE_BRIDGE:
            return paused - done
        case _:
            return paused


def _reached_by_name(destination: str, running: tuple[Running, ...]) -> frozenset[str]:
    names = frozenset(each.name for each in running)
    if destination in names:
        return frozenset({destination})
    return frozenset(name for name in names if name.startswith(f"{destination}."))


def remembered_named(order: Order, running: tuple[Running, ...], paused: frozenset[str]) -> frozenset[str]:
    done = _reached_by_name(order.call.action.destination, running)
    return remembered_as(_aim(standard_intent(order.command)), paused, done)
