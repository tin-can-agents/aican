import wave
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pytest
from aican_transcriber_faster_whisper.implementation.whisper.engine import FasterWhisper, start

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
FIXTURES = next(folder for parent in Path(__file__).parents if (folder := parent / "tests" / "fixtures").is_dir())
TINY_REVISION = (FIXTURES / "whisper_tiny.revision").read_text(encoding="utf-8").strip()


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


def speech() -> bytes:
    with wave.open(str(FIXTURES / "speech.wav"), "rb") as recording:
        return recording.readframes(recording.getnframes())


@pytest.mark.integration
async def test_the_model_named_in_the_settings_is_loaded_to_transcribe() -> None:
    recognizer = await start("tiny", revision=TINY_REVISION, device="cpu", compute_type="int8")
    transcript = await recognizer.recognize(speech(), rate=48000, language="en")
    assert transcript.text
