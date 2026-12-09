import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

from aican.features.hearing.abilities.transcribe.domain.rescue import rescued
from aican.features.hearing.domain.utterance import Dismissed

if TYPE_CHECKING:
    from collections.abc import AsyncIterable

    from aican.features.hearing.abilities.transcribe.domain.ports import (
        Report,
        SpeechRecognizer,
        Stops,
        Tell,
        Transcript,
    )

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Transcription:
    recognizer: SpeechRecognizer
    rate: int
    language: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Rescuing:
    stops: Stops
    tell: Tell


async def _recognized(transcription: Transcription, pcm: bytes) -> Transcript:
    return await transcription.recognizer.recognize(pcm, rate=transcription.rate, language=transcription.language)


async def _rescue(transcription: Transcription, sound: Dismissed, rescuing: Rescuing) -> None:
    transcript = await _recognized(transcription, sound.pcm)
    logger.info("heard %r in a dismissed sound, scores: %s", transcript.text, transcript.scores)
    for each in rescued(sound, transcript.text, stops=rescuing.stops(transcript.text)):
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
                logger.info("heard %r, scores: %s", transcript.text, transcript.scores)
                await report(transcript.text)
            case _:
                assert_never(each)
