from typing import Protocol


class Transcript(Protocol):
    @property
    def text(self) -> str: ...
    @property
    def scores(self) -> str: ...


class SpeechRecognizer(Protocol):
    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript: ...


class Report(Protocol):
    async def __call__(self, text: str, /) -> None: ...


class OwnWords(Protocol):
    def __call__(self, text: str, /) -> bool: ...
