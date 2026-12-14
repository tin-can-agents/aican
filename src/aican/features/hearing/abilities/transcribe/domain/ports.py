from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from aican.features.hearing.abilities.transcribe.domain.rescue import Keeping, Rescue


class Transcript(Protocol):
    @property
    def text(self) -> str: ...
    @property
    def scores(self) -> str: ...
    @property
    def confidence(self) -> float | None: ...


class SpeechRecognizer(Protocol):
    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript: ...


class Report(Protocol):
    async def __call__(self, text: str, confidence: float | None, /) -> None: ...


class Keeps(Protocol):
    def __call__(self, text: str, /) -> Keeping | None: ...


class Tell(Protocol):
    async def __call__(self, rescue: Rescue, /) -> None: ...
