from collections.abc import AsyncIterator
from dataclasses import dataclass

import anyio
import pytest
from anyio.abc import ObjectSendStream

from aican.features.hearing.abilities.transcribe.domain.ports import Report, SpeechRecognizer
from aican.features.hearing.abilities.transcribe.domain.transcript import Transcript
from aican.features.hearing.abilities.transcribe.implementation.transcribe import (
    Transcription,
    transcribe_utterances,
)

pytestmark = pytest.mark.anyio


@dataclass(frozen=True)
class SayingRecognizer:
    words: str

    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return Transcript(text=self.words, scores=f"{len(pcm)} bytes at {rate} Hz in {language}")


@dataclass(frozen=True)
class EchoingRecognizer:
    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return Transcript(text=f"{len(pcm)} {rate} {language}", scores="")


def transcription_by(recognizer: SpeechRecognizer) -> Transcription:
    return Transcription(recognizer=recognizer, rate=48000, language="fr")


async def one_utterance() -> AsyncIterator[bytes]:
    yield bytes(48000 * 2)


def reporting_to(sent: ObjectSendStream[str]) -> Report:
    async def report(text: str, /) -> None:
        await sent.send(text)

    return report


async def reported_by(transcribing: Transcription) -> str:
    sent, received = anyio.create_memory_object_stream[str](1)
    async with sent, received:
        await transcribe_utterances(transcribing, one_utterance(), reporting_to(sent))
        return received.receive_nowait()


async def test_an_utterance_is_reported_as_its_text() -> None:
    assert await reported_by(transcription_by(SayingRecognizer("How far along are you?"))) == "How far along are you?"


async def test_a_hallucination_is_reported_as_heard() -> None:
    assert await reported_by(transcription_by(SayingRecognizer("Thank you."))) == "Thank you."


async def test_the_recognizer_hears_the_utterance_at_its_rate_in_the_language() -> None:
    assert await reported_by(transcription_by(EchoingRecognizer())) == "96000 48000 fr"


async def test_what_is_heard_is_logged_with_its_scores(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await reported_by(transcription_by(SayingRecognizer("Pause.")))
    assert "heard 'Pause.', scores: 96000 bytes at 48000 Hz in fr" in caplog.text
