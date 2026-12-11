from dataclasses import dataclass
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


type Link = Speed | Compression


def filters_of(chain: Iterable[Link]) -> tuple[Filter, ...]:
    return tuple(each for link in chain for each in link.filters)


def rendered(filters: Iterable[Filter]) -> str:
    return ",".join(f"{name}={arguments}" for name, arguments in filters)
