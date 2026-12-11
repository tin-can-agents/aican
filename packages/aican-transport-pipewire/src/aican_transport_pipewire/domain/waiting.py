from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from aican_transport.audio import WIDTH
from aican_transport.received import Overrun, Underrun

if TYPE_CHECKING:
    from aican_transport.received import Frame, Received


@dataclass(frozen=True, slots=True, kw_only=True)
class Waiting:
    frames: tuple[Frame, ...]
    dropped: int
    missed: int


NOTHING_WAITING: Final = Waiting(frames=(), dropped=0, missed=0)


def put(waiting: Waiting, frame: Frame, bound: int) -> Waiting:
    room = max(0, len(waiting.frames) + 1 - bound)
    lost = sum(len(each.pcm) // WIDTH for each in waiting.frames[:room])
    return Waiting(frames=(*waiting.frames[room:], frame), dropped=waiting.dropped + lost, missed=waiting.missed)


def missing(waiting: Waiting, samples: int) -> Waiting:
    return Waiting(frames=waiting.frames, dropped=waiting.dropped, missed=waiting.missed + samples)


def taken(waiting: Waiting) -> tuple[Received | None, Waiting]:
    if waiting.dropped:
        return Overrun(dropped=waiting.dropped), Waiting(frames=waiting.frames, dropped=0, missed=waiting.missed)
    if waiting.missed:
        return Underrun(missed=waiting.missed), Waiting(frames=waiting.frames, dropped=0, missed=0)
    if not waiting.frames:
        return None, waiting
    return waiting.frames[0], Waiting(frames=waiting.frames[1:], dropped=0, missed=0)
