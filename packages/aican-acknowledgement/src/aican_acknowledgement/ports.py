from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from contextlib import AbstractAsyncContextManager

type Clip = tuple[str, bytes]


@dataclass(frozen=True, slots=True, kw_only=True)
class Request:
    words: str
    route: str | None
    fallback: str
    voice: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Refused:
    reason: str
    phrase: str
    matched: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Outcome:
    words: str
    sentence: str | None
    source: str
    reason: str | None
    phrasing: float | None
    voicing: float | None
    waited: float


class Cache(Protocol):
    async def __call__(self, sentence: str, /) -> bytes | None: ...
    async def prune(self) -> None: ...


class Voice(Protocol):
    @property
    def fingerprint(self) -> str: ...
    def cache(self, name: str, /) -> Cache: ...


class Prepare(Protocol):
    async def __call__(self, voice: Voice, /, *, live: str) -> None: ...


class Voices(Protocol):
    def following(self, prepare: Prepare, /) -> AbstractAsyncContextManager[None]: ...
    async def whole(self, sentence: str, /) -> bytes | None: ...


class Review(Protocol):
    def __call__(self, text: str, /, *, last: str | None) -> str | Refused: ...


class Tell(Protocol):
    def __call__(self, outcome: Outcome, /) -> None: ...


@runtime_checkable
class Acknowledgement(Protocol):
    def anticipate(self, request: Request, /) -> None: ...
    def said(self, sentence: str, /) -> None: ...
    async def __call__(self, request: Request, /) -> Clip | None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Bridge:
    voices: Voices
    review: Review | None
    tell: Tell
    fallback: Acknowledgement | None


@runtime_checkable
class Joinable(Protocol):
    def joined(self, bridge: Bridge, /) -> AbstractAsyncContextManager[Acknowledgement]: ...


@runtime_checkable
class AcknowledgementAdapter(Adapter[Joinable], Protocol):
    pass
