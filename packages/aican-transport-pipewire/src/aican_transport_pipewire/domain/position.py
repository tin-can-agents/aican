from dataclasses import dataclass
from typing import Final

from aican_transport.audio import RATE

WRAP: Final = 2**32
LONGEST_GAP: Final = RATE * 60


@dataclass(frozen=True, slots=True, kw_only=True)
class Position:
    frame: int | None
    period: int
    samples: int


START: Final = Position(frame=None, period=0, samples=0)


def _passed(position: Position, frame: int) -> int:
    if position.frame is None:
        return 0
    passed = (frame - position.frame) % WRAP
    return passed if passed <= LONGEST_GAP else position.period


def moved(position: Position, *, frame: int, period: int) -> Position:
    return Position(frame=frame, period=period, samples=position.samples + _passed(position, frame))
