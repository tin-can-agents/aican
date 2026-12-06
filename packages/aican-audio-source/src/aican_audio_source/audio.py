from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

RATE: Final = 48_000
WIDTH: Final = 2
CHANNELS: Final = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioRefused:
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioUnreadable:
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Audio:
    name: str
    frames: Iterator[bytes | AudioUnreadable]
    live: bool


def unreadable(reason: str, /) -> AudioUnreadable:
    return AudioUnreadable(reason=reason)


type Decoder = Callable[[str, int], Iterator[bytes | AudioUnreadable]]
