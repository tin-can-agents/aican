from dataclasses import dataclass
from enum import Enum, auto
from typing import TYPE_CHECKING, Final

from aican.features.speaking.abilities.mix.domain.levels import FIXED, Trim

if TYPE_CHECKING:
    from collections.abc import Mapping

UNITY: Final = 1.0


class Kind(Enum):
    VOICE = auto()
    SIGNAL = auto()
    ALARM = auto()
    NOTIFICATION = auto()
    CLIP = auto()
    PROGRAMS = auto()
    HOLD_MUSIC = auto()


class Flow(Enum):
    IN_TURN = auto()
    AT_ONCE = auto()
    LIVE = auto()


class Pausing(Enum):
    PASSES = auto()
    WAITS = auto()
    GOES_ON_UNHEARD = auto()


@dataclass(frozen=True, slots=True, kw_only=True)
class Rank:
    priority: int
    flow: Flow


RANKS: Final[Mapping[Kind, Rank]] = {
    Kind.VOICE: Rank(priority=6, flow=Flow.IN_TURN),
    Kind.SIGNAL: Rank(priority=6, flow=Flow.AT_ONCE),
    Kind.ALARM: Rank(priority=5, flow=Flow.LIVE),
    Kind.NOTIFICATION: Rank(priority=4, flow=Flow.LIVE),
    Kind.CLIP: Rank(priority=3, flow=Flow.IN_TURN),
    Kind.PROGRAMS: Rank(priority=2, flow=Flow.LIVE),
    Kind.HOLD_MUSIC: Rank(priority=1, flow=Flow.AT_ONCE),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Treatment:
    gain: float
    pausing: Pausing
    trim: Trim


@dataclass(frozen=True, slots=True, kw_only=True)
class Channel:
    priority: int
    flow: Flow
    gain: float
    pausing: Pausing
    trim: Trim


UNTREATED: Final[Mapping[Kind, Treatment]] = {
    kind: Treatment(gain=UNITY, pausing=Pausing.PASSES, trim=FIXED) for kind in Kind
}


def channels(treatments: Mapping[Kind, Treatment]) -> Mapping[Kind, Channel]:
    return {
        kind: Channel(
            priority=rank.priority,
            flow=rank.flow,
            gain=treatments[kind].gain,
            pausing=treatments[kind].pausing,
            trim=treatments[kind].trim,
        )
        for kind, rank in RANKS.items()
    }
