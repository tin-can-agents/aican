from dataclasses import dataclass
from enum import Enum
from typing import Protocol, runtime_checkable

from aican_kernel.adapter import Adapter


class Stream(Enum):
    HEARD = "heard"
    PLAYED = "played"


@dataclass(frozen=True, slots=True, kw_only=True)
class Sound:
    pcm: bytes
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Take:
    stream: Stream
    start: float
    sounds: tuple[Sound, ...]


class Takes(Protocol):
    @property
    def streams(self) -> frozenset[Stream]: ...
    async def keep(self, take: Take, /) -> None: ...


@runtime_checkable
class RecordingAdapter(Adapter[Takes | None], Protocol): ...
