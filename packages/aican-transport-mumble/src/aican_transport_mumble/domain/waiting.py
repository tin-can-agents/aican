from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from aican_transport.audio import WIDTH
from aican_transport.received import Frame, Overrun

if TYPE_CHECKING:
    from aican_transport.received import Received


@dataclass(frozen=True, slots=True, kw_only=True)
class Waiting:
    items: tuple[Received, ...]
    dropped: int


NOTHING_WAITING: Final = Waiting(items=(), dropped=0)


def _without_the_oldest(waiting: Waiting, oldest: int, frame: Frame) -> Waiting:
    return Waiting(
        items=waiting.items[:oldest] + waiting.items[oldest + 1 :],
        dropped=waiting.dropped + len(frame.pcm) // WIDTH,
    )


def _with_room(waiting: Waiting, bound: int) -> Waiting:
    frames = [(index, each) for index, each in enumerate(waiting.items) if isinstance(each, Frame)]
    return _without_the_oldest(waiting, *frames[0]) if len(frames) >= bound else waiting


def put(waiting: Waiting, item: Received, bound: int) -> Waiting:
    room = _with_room(waiting, bound) if isinstance(item, Frame) else waiting
    return Waiting(items=(*room.items, item), dropped=room.dropped)


def taken(waiting: Waiting) -> tuple[Received, Waiting] | None:
    if not waiting.items:
        return None
    if waiting.dropped:
        return Overrun(dropped=waiting.dropped), Waiting(items=waiting.items, dropped=0)
    return waiting.items[0], Waiting(items=waiting.items[1:], dropped=0)
