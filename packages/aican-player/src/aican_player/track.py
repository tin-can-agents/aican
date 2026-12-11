from dataclasses import dataclass
from typing import Final, override

RATE: Final = 48_000


@dataclass(frozen=True, slots=True, kw_only=True)
class Track:
    location: str
    shown: str
    live: bool
    timeout: float | None

    @override
    def __repr__(self) -> str:
        return f"Track({self.shown!r})"


@dataclass(frozen=True, slots=True, kw_only=True)
class Ended:
    heard: bool
    reason: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Fades:
    rise: float
    fall: float
