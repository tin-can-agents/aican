from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from rapidfuzz import fuzz

from aican_echo_filter_rapidfuzz.own_words import EchoRules
from aican_echo_filter_rapidfuzz.recent_sayings import RecentSayings

if TYPE_CHECKING:
    from collections.abc import Callable

FULL_SCORE: Final = 100.0


@dataclass(frozen=True, slots=True)
class RapidfuzzLikeness:
    def of(self, heard: str, said: str, /) -> float:
        return fuzz.ratio(heard, said) / FULL_SCORE

    def inside(self, heard: str, said: str, /) -> float:
        return fuzz.partial_ratio(heard, said) / FULL_SCORE


def opened_filter(window: float, fewest_words: int, likeness: float, clock: Callable[[], float]) -> RecentSayings:
    rules = EchoRules(window=window, fewest_words=fewest_words, likeness=likeness)
    return RecentSayings(likeness=RapidfuzzLikeness(), rules=rules, clock=clock)
