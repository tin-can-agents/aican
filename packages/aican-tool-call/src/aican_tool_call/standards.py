from dataclasses import dataclass
from enum import Enum


class Aim(Enum):
    NAMED = "named"
    EVERY_ACTIVE = "every active"
    PAUSED_BY_THE_BRIDGE = "paused by the bridge"
    LATEST_ACTIVE = "latest active"


@dataclass(frozen=True, slots=True, kw_only=True)
class Level:
    slot: str
    scale: float
    parameter: str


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
