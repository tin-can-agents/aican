from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True, slots=True, kw_only=True)
class Level:
    slot: str
    scale: float
    parameter: str


class Aim(Enum):
    NAMED = "named"
    EVERY_ACTIVE = "every active"
    PAUSED_BY_THE_BRIDGE = "paused by the bridge"
    LATEST_ACTIVE = "latest active"


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneBy:
    command: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RestoredFrom:
    command: str
    parameter: str


type Undoing = UndoneBy | RestoredFrom


@dataclass(frozen=True, slots=True, kw_only=True)
class StandardOrder:
    intent: str | None
    command: str
    undoing: Undoing | None
    direct: bool
    level: Level | None
    aim: Aim


@dataclass(frozen=True, slots=True, kw_only=True)
class Standard:
    prefix: str
    domain: str
    orders: tuple[StandardOrder, ...]


type Standards = tuple[Standard, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Found:
    command: str
    order: StandardOrder


def _all(standards: Standards) -> tuple[Found, ...]:
    return tuple(
        Found(command=f"{standard.prefix}.{order.command}", order=order)
        for standard in standards
        for order in standard.orders
    )


def asked_by(standards: Standards, intent: str) -> Found | None:
    return next((found for found in _all(standards) if found.order.intent == intent), None)


def running(standards: Standards, command: str) -> StandardOrder | None:
    return next((found.order for found in _all(standards) if found.command == command), None)


def standard_intent(standards: Standards, command: str) -> str | None:
    order = running(standards, command)
    return None if order is None else order.intent


def aim_of(standards: Standards, intent: str | None) -> Aim:
    found = None if intent is None else asked_by(standards, intent)
    return Aim.NAMED if found is None else found.order.aim


def domains_of(standards: Standards, commands: tuple[str, ...]) -> tuple[str, ...]:
    prefixes = {name.rpartition(".")[0] for name in commands}
    return tuple(dict.fromkeys(standard.domain for standard in standards if standard.prefix in prefixes))


def standard_domains(standards: Standards) -> dict[str, str]:
    return {order.intent: standard.domain for standard in standards for order in standard.orders if order.intent}
