from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol

import anyio
from aican_kernel.events import Failed
from aican_kernel.problems import Category, Problem

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_kernel.adapter import Context
    from aican_transcriber.transcript import Transcript

LAST_WORD: Final = 1.0


class Recognizer(Protocol):
    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Reporting:
    recognizer: Recognizer
    context: Context
    model: str

    @property
    def attributes(self) -> Mapping[str, str]:
        return {"aican.whisper.model": self.model}

    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        try:
            return await self.recognizer.recognize(pcm, rate=rate, language=language)
        except Exception as error:
            problem = Problem(
                category=Category.STOPPED_WHILE_RUNNING,
                message="the speech recognizer could not transcribe a sentence",
                detail=f"{type(error).__name__}: {error}",
            )
            with anyio.move_on_after(LAST_WORD, shield=True):
                await self.context.publish(Failed(brick=self.context.brick, problem=problem))
            raise
