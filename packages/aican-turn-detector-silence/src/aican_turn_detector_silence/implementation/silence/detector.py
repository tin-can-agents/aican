from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from aican_turn_detector.ports import TurnDetector

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True, slots=True)
class Silence(TurnDetector):
    @property
    @override
    def short_pause(self) -> None:
        return None

    @property
    @override
    def unfinished_silence(self) -> None:
        return None

    @property
    @override
    def threshold(self) -> None:
        return None

    @property
    @override
    def attributes(self) -> Mapping[str, str | float | bool]:
        return {"aican.hearing.smart_turn": False}

    @override
    def probability(self, _pcm: bytes, _rate: int, /) -> float:
        return 0.0
