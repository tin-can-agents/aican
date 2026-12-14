from collections.abc import AsyncIterator
from dataclasses import dataclass

import anyio
import pytest
from aican_transcriber.transcript import Transcript
from anyio.abc import ObjectSendStream

from aican.features.hearing.abilities.transcribe.domain.ports import Keeps, Report, SpeechRecognizer
from aican.features.hearing.abilities.transcribe.domain.rescue import Dropped, Ended, Keeping, Rescue, Said
from aican.features.hearing.abilities.transcribe.implementation.transcribe import (
    Rescuing,
    Transcription,
    transcribe_utterances,
)
from aican.features.hearing.domain.utterance import Dismissed

pytestmark = pytest.mark.anyio


@dataclass(frozen=True)
class SayingRecognizer:
    words: str

    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return Transcript(text=self.words, scores=f"{len(pcm)} bytes at {rate} Hz in {language}", confidence=None)


@dataclass(frozen=True)
class UnsureRecognizer:
    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return Transcript(text="Au revoir.", scores=f"{len(pcm)} {rate} {language}", confidence=-1.03)


@dataclass(frozen=True)
class EchoingRecognizer:
    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return Transcript(text=f"{len(pcm)} {rate} {language}", scores="", confidence=None)


def transcription_by(recognizer: SpeechRecognizer) -> Transcription:
    return Transcription(recognizer=recognizer, rate=48000, language="fr", written=lambda: True)


async def one_utterance() -> AsyncIterator[bytes]:
    yield bytes(48000 * 2)


def reporting_to(sent: ObjectSendStream[tuple[str, float | None]]) -> Report:
    async def report(text: str, confidence: float | None, /) -> None:
        await sent.send((text, confidence))

    return report


async def told_nothing(_rescue: Rescue, /) -> None:
    pass


def kept_when(words: str, keeping: Keeping) -> Keeps:
    return lambda text: keeping if text == words else None


def stopping_on(words: str) -> Rescuing:
    return Rescuing(keeps=kept_when(words, Keeping.STOP), tell=told_nothing)


async def reported_with_confidence(transcribing: Transcription) -> tuple[str, float | None]:
    sent, received = anyio.create_memory_object_stream[tuple[str, float | None]](1)
    async with sent, received:
        await transcribe_utterances(transcribing, one_utterance(), reporting_to(sent), stopping_on("Stop."))
        return received.receive_nowait()


async def reported_by(transcribing: Transcription) -> str:
    return (await reported_with_confidence(transcribing))[0]


SHORT_STOP = Dismissed(voice=0.12, duration=0.8, pcm=bytes(4800), ended=1.5)


async def one_dismissed_sound() -> AsyncIterator[bytes | Dismissed]:
    yield SHORT_STOP


async def nothing_reported(_text: str, _confidence: float | None, /) -> None:
    pass


async def told_by(transcribing: Transcription, stopping: str, keeping: Keeping = Keeping.STOP) -> list[Rescue]:
    told: list[Rescue] = []

    async def tell(rescue: Rescue, /) -> None:
        told.append(rescue)

    rescuing = Rescuing(keeps=kept_when(stopping, keeping), tell=tell)
    await transcribe_utterances(transcribing, one_dismissed_sound(), nothing_reported, rescuing)
    return told


async def test_an_utterance_is_reported_as_its_text() -> None:
    assert await reported_by(transcription_by(SayingRecognizer("How far along are you?"))) == "How far along are you?"


async def test_an_utterance_is_reported_with_the_confidence_of_the_recognizer() -> None:
    assert await reported_with_confidence(transcription_by(UnsureRecognizer())) == ("Au revoir.", -1.03)


async def test_a_hallucination_is_reported_as_heard() -> None:
    assert await reported_by(transcription_by(SayingRecognizer("Thank you."))) == "Thank you."


async def test_the_recognizer_hears_the_utterance_at_its_rate_in_the_language() -> None:
    assert await reported_by(transcription_by(EchoingRecognizer())) == "96000 48000 fr"


async def test_what_is_heard_is_logged_with_its_scores(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await reported_by(transcription_by(SayingRecognizer("Pause.")))
    assert "heard 'Pause.', scores: 96000 bytes at 48000 Hz in fr" in caplog.text


async def test_a_dismissed_sound_heard_as_a_stop_is_told_as_ended_then_said() -> None:
    assert await told_by(transcription_by(SayingRecognizer("Stop.")), "Stop.") == [
        Ended(at=1.5),
        Said(text="Stop.", keeping=Keeping.STOP),
    ]


async def test_a_dismissed_sound_heard_as_the_awaited_yes_is_told_as_ended_then_said() -> None:
    assert await told_by(transcription_by(SayingRecognizer("Oui.")), "Oui.", Keeping.YES) == [
        Ended(at=1.5),
        Said(text="Oui.", keeping=Keeping.YES),
    ]


async def test_a_dismissed_sound_heard_as_anything_else_stays_dismissed() -> None:
    assert await told_by(transcription_by(SayingRecognizer("Merci.")), "Stop.") == [Dropped(voice=0.12, duration=0.8)]


async def test_the_recognizer_hears_the_audio_of_the_dismissed_sound() -> None:
    assert await told_by(transcription_by(EchoingRecognizer()), "4800 48000 fr") == [
        Ended(at=1.5),
        Said(text="4800 48000 fr", keeping=Keeping.STOP),
    ]


async def test_what_is_heard_in_a_dismissed_sound_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await told_by(transcription_by(SayingRecognizer("Stop.")), "Stop.")
    assert "heard 'Stop.' in a dismissed sound, scores: 4800 bytes at 48000 Hz in fr" in caplog.text


def unwritten(words: str) -> Transcription:
    return Transcription(recognizer=SayingRecognizer(words), rate=48000, language="fr", written=lambda: False)


async def test_words_heard_while_nothing_is_written_are_logged_without_them(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await reported_by(unwritten("Pause."))
    assert caplog.messages == ["heard words, kept out of the log while the listening is paused"]


async def test_a_dismissed_sound_heard_while_nothing_is_written_is_logged_without_its_words(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("INFO")
    _ = await told_by(unwritten("Stop."), "Stop.")
    assert caplog.messages == ["heard words in a dismissed sound, kept out of the log while the listening is paused"]
