from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aican.features.hearing.domain.utterance import Dismissed


class Keeping(Enum):
    STOP = "stop"
    YES = "yes"


@dataclass(frozen=True, slots=True, kw_only=True)
class Begun:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Ended:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Said:
    text: str
    keeping: Keeping


@dataclass(frozen=True, slots=True, kw_only=True)
class Dropped:
    voice: float
    duration: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Unheard:
    duration: float


type Rescue = Begun | Ended | Said | Dropped | Unheard


def _left(sound: Dismissed) -> Dropped | Unheard:
    return Dropped(voice=sound.voice, duration=sound.duration) if sound.voice > 0 else Unheard(duration=sound.duration)


def rescued(sound: Dismissed, text: str, *, keeping: Keeping | None) -> tuple[Rescue, ...]:
    if keeping is None:
        return (_left(sound),)
    begun = () if sound.voice > 0 else (Begun(at=sound.ended),)
    return (*begun, Ended(at=sound.ended), Said(text=text, keeping=keeping))
