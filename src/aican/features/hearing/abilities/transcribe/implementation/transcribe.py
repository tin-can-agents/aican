import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import AsyncIterable

    from aican.features.hearing.abilities.transcribe.domain.ports import Report, SpeechRecognizer

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Transcription:
    recognizer: SpeechRecognizer
    rate: int
    language: str


async def transcribe_utterances(
    transcription: Transcription,
    utterances: AsyncIterable[bytes],
    report: Report,
) -> None:
    async for pcm in utterances:
        transcript = await transcription.recognizer.recognize(
            pcm, rate=transcription.rate, language=transcription.language
        )
        logger.info("heard %r, scores: %s", transcript.text, transcript.scores)
        await report(transcript.text)
