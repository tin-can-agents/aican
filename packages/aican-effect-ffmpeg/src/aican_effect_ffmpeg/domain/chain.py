from dataclasses import dataclass
from functools import reduce
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterable

type Filter = tuple[str, str]

NATURAL: Final = 1.0


def linear(decibels: float) -> float:
    return 10 ** (decibels / 20)


@dataclass(frozen=True, slots=True, kw_only=True)
class Speed:
    factor: float

    @property
    def filters(self) -> tuple[Filter, ...]:
        return () if self.factor == NATURAL else (("atempo", str(self.factor)),)


@dataclass(frozen=True, slots=True, kw_only=True)
class Compression:
    threshold: float
    ratio: float
    attack: float
    release: float
    makeup: float

    @property
    def filters(self) -> tuple[Filter, ...]:
        arguments = (
            f"threshold={linear(self.threshold)}:ratio={self.ratio}:attack={self.attack}"
            f":release={self.release}:makeup={linear(self.makeup)}"
        )
        return (("acompressor", arguments),)


@dataclass(frozen=True, slots=True, kw_only=True)
class Loudness:
    target: float

    @property
    def fingerprint(self) -> str:
        return f"ebur128=target={self.target}"

    def gain(self, measured: float | None) -> Filter:
        return ("volume", f"{0.0 if measured is None else self.target - measured}dB")


type Filtered = Speed | Compression
type Link = Filtered | Loudness
type Stage = tuple[Filter, ...] | Loudness

NO_STAGE: Final[tuple[Stage, ...]] = ()


def filters_of(chain: Iterable[Filtered]) -> tuple[Filter, ...]:
    return tuple(each for link in chain for each in link.filters)


def rendered(filters: Iterable[Filter]) -> str:
    return ",".join(f"{name}={arguments}" for name, arguments in filters)


def _following(stages: tuple[Stage, ...], link: Link) -> tuple[Stage, ...]:
    if isinstance(link, Loudness):
        return (*stages, link)
    match stages:
        case (*before, tuple() as filters):
            return (*before, (*filters, *link.filters))
        case _:
            return (*stages, link.filters)


def stages_of(chain: Iterable[Link]) -> tuple[Stage, ...]:
    return tuple(stage for stage in reduce(_following, chain, NO_STAGE) if stage)


def fingerprint_of(chain: Iterable[Link]) -> str:
    return ",".join(stage.fingerprint if isinstance(stage, Loudness) else rendered(stage) for stage in stages_of(chain))
