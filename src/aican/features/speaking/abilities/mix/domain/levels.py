from dataclasses import dataclass
from enum import Enum, auto
from typing import Final

DECIBELS_PER_TENFOLD: Final = 20.0
AS_SET: Final = 0.0


class Bound(Enum):
    CEILING = auto()
    FLOOR = auto()


class Direction(Enum):
    LOUDER = 1
    SOFTER = -1


@dataclass(frozen=True, slots=True, kw_only=True)
class Trim:
    step: float
    ceiling: float
    floor: float


FIXED: Final = Trim(step=0.0, ceiling=AS_SET, floor=AS_SET)


@dataclass(frozen=True, slots=True, kw_only=True)
class AtLimit:
    bound: Bound
    offset: float


def bounded(offset: float, trim: Trim) -> float:
    return min(trim.ceiling, max(trim.floor, offset))


def stepped(offset: float, direction: Direction, trim: Trim) -> float | AtLimit:
    moved = bounded(offset + direction.value * trim.step, trim)
    if moved == offset:
        return AtLimit(bound=Bound.CEILING if direction is Direction.LOUDER else Bound.FLOOR, offset=offset)
    return moved


def amplified(gain: float, offset: float) -> float:
    return gain * 10 ** (offset / DECIBELS_PER_TENFOLD)
