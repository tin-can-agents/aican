from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Intent,
    Order,
    Repertoire,
    Unnamed,
    Unrunnable,
    named_order,
)
from aican.features.control.abilities.recognize_orders.domain.standards import Aim, aim_of, standard_intent

if TYPE_CHECKING:
    from aican.features.control.abilities.recognize_orders.domain.standards import Standards
    from aican.features.control.domain.running import Running


@dataclass(frozen=True, slots=True, kw_only=True)
class Aimed:
    orders: tuple[Order, ...]
    refusals: tuple[Unrunnable, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Unaimed:
    intent: str
    reason: str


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
    return replace(order, call=replace(order.call, instance=name))


def aimed(
    unnamed: Unnamed, running: tuple[Running, ...], paused: frozenset[str], repertoire: Repertoire
) -> Aimed | Unaimed:
    return aimed_as(unnamed, aim_of(repertoire.standards, unnamed.intent), running, paused, repertoire)


def aimed_as(
    unnamed: Unnamed, aim: Aim, running: tuple[Running, ...], paused: frozenset[str], repertoire: Repertoire
) -> Aimed | Unaimed:
    targets = _targets(aim, running, paused)
    if isinstance(targets, str):
        return Unaimed(intent=unnamed.intent, reason=targets)
    intent = Intent(channel=None, name=unnamed.intent, tool=None, slots=unnamed.slots)
    found = tuple((target, named_order(intent, target.alias, repertoire)) for target in targets)
    return Aimed(
        orders=tuple(_on(order, target.name) for target, order in found if isinstance(order, Order)),
        refusals=tuple(order for _, order in found if isinstance(order, Unrunnable)),
    )


def remembered(unnamed: Unnamed, paused: frozenset[str], done: frozenset[str], standards: Standards) -> frozenset[str]:
    return remembered_as(aim_of(standards, unnamed.intent), paused, done)


def remembered_as(aim: Aim, paused: frozenset[str], done: frozenset[str]) -> frozenset[str]:
    match aim:
        case Aim.EVERY_ACTIVE:
            return paused | done
        case Aim.PAUSED_BY_THE_BRIDGE:
            return paused - done
        case _:
            return paused


def remembered_named(
    order: Order, running: tuple[Running, ...], paused: frozenset[str], standards: Standards
) -> frozenset[str]:
    done = frozenset(each.name for each in running if each.alias == order.alias and each.main)
    return remembered_as(aim_of(standards, standard_intent(standards, order.command)), paused, done)
