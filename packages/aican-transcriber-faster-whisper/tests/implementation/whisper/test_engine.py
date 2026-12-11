from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import pytest
from aican_transcriber_faster_whisper.implementation.whisper.engine import FasterWhisper

pytestmark = pytest.mark.anyio


@dataclass(frozen=True)
class FakeSegment:
    text: str
    no_speech_prob: float
    avg_logprob: float


@dataclass(frozen=True)
class FakeModel:
    segments: tuple[FakeSegment, ...]

    def transcribe(self, audio: npt.NDArray[np.float32], **options: object) -> tuple[Iterable[FakeSegment], object]:
        return iter(self.segments), (audio.size, options)


@dataclass(frozen=True)
class LanguageEchoingModel:
    def transcribe(
        self, audio: npt.NDArray[np.float32], *, language: str | None = None, **options: object
    ) -> tuple[Iterable[FakeSegment], object]:
        return iter((FakeSegment(f"{language}", 0.0, 0.0),)), (audio.size, options)


@dataclass(frozen=True)
class SizeEchoingModel:
    def transcribe(self, audio: npt.NDArray[np.float32], **options: object) -> tuple[Iterable[FakeSegment], object]:
        return iter((FakeSegment(f"{audio.size}", 0.0, 0.0),)), options


ONE_SECOND = bytes(48000 * 2)


async def test_what_whisper_hears_comes_back_as_a_transcript() -> None:
    model = FakeModel(segments=(FakeSegment(" Hello", 0.1, -0.2), FakeSegment(" Marc. ", 0.05, -0.3)))
    transcript = await FasterWhisper(model).recognize(ONE_SECOND, rate=48000, language="fr")
    assert transcript.text == "Hello Marc."


async def test_whisper_hears_the_language_asked() -> None:
    transcript = await FasterWhisper(LanguageEchoingModel()).recognize(ONE_SECOND, rate=48000, language="de")
    assert transcript.text == "de"


async def test_whisper_hears_the_audio_at_its_own_rate() -> None:
    transcript = await FasterWhisper(SizeEchoingModel()).recognize(ONE_SECOND, rate=48000, language="fr")
    assert transcript.text == "16000"
