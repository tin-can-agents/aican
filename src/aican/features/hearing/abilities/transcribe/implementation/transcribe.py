import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

from aican.features.hearing.abilities.transcribe.domain.rescue import rescued
from aican.features.hearing.domain.utterance import Dismissed

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Callable

    from aican.features.hearing.abilities.transcribe.domain.ports import (
        Keeps,
        Report,
        SpeechRecognizer,
        Tell,
        Transcript,
    )

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Transcription:
    recognizer: SpeechRecognizer
    rate: int
    language: str
    written: Callable[[], bool]


@dataclass(frozen=True, slots=True, kw_only=True)
class Rescuing:
    keeps: Keeps
    tell: Tell


async def _recognized(transcription: Transcription, pcm: bytes) -> Transcript:
    return await transcription.recognizer.recognize(pcm, rate=transcription.rate, language=transcription.language)


def _log(transcription: Transcription, transcript: Transcript, where: str) -> None:
    if transcription.written():
        logger.info("heard %r%s, scores: %s", transcript.text, where, transcript.scores)
    else:
        logger.info("heard words%s, kept out of the log while the listening is paused", where)


async def _rescue(transcription: Transcription, sound: Dismissed, rescuing: Rescuing) -> None:
    transcript = await _recognized(transcription, sound.pcm)
    _log(transcription, transcript, " in a dismissed sound")
    for each in rescued(sound, transcript.text, keeping=rescuing.keeps(transcript.text)):
        await rescuing.tell(each)


async def transcribe_utterances(
    transcription: Transcription,
    utterances: AsyncIterable[bytes | Dismissed],
    report: Report,
    rescuing: Rescuing,
) -> None:
    async for each in utterances:
        match each:
            case Dismissed():
                await _rescue(transcription, each, rescuing)
            case bytes():
                transcript = await _recognized(transcription, each)
                _log(transcription, transcript, "")
                await report(transcript.text, transcript.confidence)
            case _:
                assert_never(each)
