from dataclasses import dataclass, replace
from enum import Enum
from itertools import dropwhile
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


class Mode(Enum):
    SHUFFLED = "shuffled"
    IN_ORDER = "in_order"


@dataclass(frozen=True, slots=True, kw_only=True)
class Reading:
    mode: Mode
    repeat: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Queue[T]:
    whole: tuple[T, ...]
    ahead: tuple[T, ...]
    last: T | None


def nothing_queued[T]() -> Queue[T]:
    return Queue(whole=(), ahead=(), last=None)


def over[T](queue: Queue[T], reading: Reading) -> bool:
    return bool(queue.whole) and not queue.ahead and not reading.repeat


def _apart[T](drawn: tuple[T, ...], last: T | None, key: Callable[[T], str]) -> tuple[T, ...]:
    first, rest = drawn[:1], drawn[1:]
    return (*rest, *first) if last is not None and first and key(*first) == key(last) else drawn


def passing[T](
    queue: Queue[T],
    reading: Reading,
    whole: tuple[T, ...],
    draw: Callable[[tuple[T, ...]], tuple[T, ...]],
    key: Callable[[T], str],
) -> Queue[T]:
    ahead = whole if reading.mode is Mode.IN_ORDER else _apart(draw(whole), queue.last, key)
    return replace(queue, whole=whole, ahead=ahead)


def taken[T](queue: Queue[T]) -> Queue[T]:
    last, *ahead = queue.ahead
    return replace(queue, ahead=tuple(ahead), last=last)


def alone[T](queue: Queue[T]) -> bool:
    return len(queue.whole) == 1


def put_back[T](queue: Queue[T]) -> Queue[T]:
    return queue if queue.last is None else replace(queue, ahead=(queue.last, *queue.ahead))


def reordered[T](
    queue: Queue[T], mode: Mode, draw: Callable[[tuple[T, ...]], tuple[T, ...]], key: Callable[[T], str]
) -> Queue[T]:
    if mode is Mode.SHUFFLED:
        return replace(queue, ahead=draw(queue.ahead))
    if queue.last is None:
        return replace(queue, ahead=queue.whole)
    last = key(queue.last)
    return replace(queue, ahead=tuple(dropwhile(lambda track: key(track) != last, queue.whole))[1:])
