from dataclasses import dataclass
from typing import override


@dataclass(frozen=True, slots=True, kw_only=True)
class Address:
    location: str
    shown: str

    @override
    def __repr__(self) -> str:
        return f"Address({self.shown!r})"


@dataclass(frozen=True, slots=True, kw_only=True)
class Track:
    title: str
    artist: str | None
    address: Address
    live: bool
    timeout: float | None

    @property
    def key(self) -> str:
        return self.address.shown

    @property
    def label(self) -> str:
        return self.title if self.artist is None else f"{self.artist} - {self.title}"


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioRefused:
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioAmbiguous:
    names: tuple[str, ...]


type Tracks = tuple[Track, ...]
