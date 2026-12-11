from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping


@dataclass(frozen=True, slots=True, kw_only=True)
class SynthesisFailed:
    sentence: str
    reason: str


@runtime_checkable
class Cache(Protocol):
    async def __call__(self, sentence: str, /) -> bytes | None: ...
    async def stored(self, sentence: str, /) -> bytes | None: ...
    async def prune(self) -> None: ...


class Shape(Protocol):
    def push(self, pcm: bytes, /) -> bytes: ...
    def end(self) -> bytes: ...


class Shaping(Protocol):
    @property
    def fingerprint(self) -> str: ...
    def started(self) -> Shape: ...
    def whole(self, pcm: bytes, /) -> bytes: ...


@runtime_checkable
class Synthesis(Protocol):
    @property
    def fingerprint(self) -> str: ...
    @property
    def attributes(self) -> Mapping[str, str]: ...
    async def whole(self, sentence: str, /) -> bytes | SynthesisFailed: ...
    async def stream(self, sentence: str, hear: Callable[[bytes], Awaitable[None]], /) -> SynthesisFailed | None: ...
    def cache(self, name: str, /) -> Cache: ...
    def shaped(self, shaping: Shaping, /) -> Synthesis: ...


@runtime_checkable
class SpeechAdapter(Adapter[Synthesis], Protocol):
    pass
