import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final

from aican_transcriber.discovery import transcriber_adapter
from aican_transcriber.transcript import Transcript
from aican_turn_detector.discovery import turn_detector_adapter
from aican_voice_detector.discovery import voice_detector_adapter

from aican.entrypoints.adapters import adapter_of, context_of, section_of
from aican.entrypoints.lifecycle import Cut, published
from aican.features.conversation.domain.end_of_turn import Combination, EndOfTurn, EndRule

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Publish
    from aican_transcriber.ports import Transcriber
    from aican_turn_detector.ports import TurnDetector
    from aican_voice_detector.ports import VoiceDetector

    from aican.configuration.settings import EndOfTurnSettings, SpeechRecognitionSettings, VoiceActivitySettings
    from aican.entrypoints.lifecycle import Switched

logger = logging.getLogger(__name__)

VOICE_ACTIVITY: Final = "voice_activity"
END_OF_TURN: Final = "end_of_turn"
SPEECH_RECOGNITION: Final = "speech_recognition"


def opened_voice_detector(
    settings: VoiceActivitySettings, publish: Publish
) -> AbstractAsyncContextManager[VoiceDetector]:
    adapter = adapter_of(voice_detector_adapter, settings, "voice detector")
    opening = adapter.opened(section_of(settings), context_of(VOICE_ACTIVITY, publish, partial(section_of, settings)))
    return published(VOICE_ACTIVITY, opening, publish)


def refusal_of(detector: TurnDetector, silence: float) -> str | None:
    if detector.short_pause is not None and detector.short_pause >= silence:
        return "short_pause must be shorter than silence"
    if detector.unfinished_silence is not None and detector.unfinished_silence <= silence:
        return "unfinished_silence must be longer than silence"
    return None


@asynccontextmanager
async def _bounded(opening: AbstractAsyncContextManager[TurnDetector], silence: float) -> AsyncGenerator[TurnDetector]:
    async with opening as detector:
        refusal = refusal_of(detector, silence)
        if refusal is not None:
            raise ValueError(refusal)
        yield detector


def opened_turn_detector(settings: EndOfTurnSettings, publish: Publish) -> AbstractAsyncContextManager[TurnDetector]:
    adapter = adapter_of(turn_detector_adapter, settings, "turn detector")
    opening = adapter.opened(section_of(settings), context_of(END_OF_TURN, publish, partial(section_of, settings)))
    return published(END_OF_TURN, _bounded(opening, settings.silence), publish)


def end_of_turn_of(settings: EndOfTurnSettings) -> EndOfTurn:
    return EndOfTurn(
        rules=tuple(
            EndRule(silence=rule.silence, turn_probability=rule.turn_probability, complete_text=rule.complete_text)
            for rule in settings.rules
        ),
        combine=Combination(settings.combine),
        settle=settings.settle,
    )


def opened_transcriber(
    settings: SpeechRecognitionSettings, publish: Publish
) -> AbstractAsyncContextManager[Transcriber]:
    adapter = adapter_of(transcriber_adapter, settings, "speech recognizer")
    opening = adapter.opened(
        section_of(settings), context_of(SPEECH_RECOGNITION, publish, partial(section_of, settings))
    )
    return published(SPEECH_RECOGNITION, opening, publish)


@dataclass(frozen=True, slots=True, kw_only=True)
class Detecting:
    switch: Switched[VoiceDetector]
    rate: int

    def __call__(self, pcm: bytes, /) -> float:
        return self.switch.current.probability(pcm, self.rate)


@dataclass(frozen=True, slots=True, kw_only=True)
class Judging:
    switch: Switched[TurnDetector]
    rate: int

    def __call__(self, pcm: bytes, /) -> float:
        started = time.perf_counter()
        probability = self.switch.current.probability(pcm, self.rate)
        logger.info("end of turn judged in %.0f ms", (time.perf_counter() - started) * 1000)
        return probability


@dataclass(frozen=True, slots=True, kw_only=True)
class Recognizing:
    switch: Switched[Transcriber]

    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        async def recognized(transcriber: Transcriber) -> Transcript:
            return await transcriber.recognize(pcm, rate=rate, language=language)

        match await self.switch.call(recognized):
            case Cut(port=port):
                return Transcript(text="", scores=f"cut: the {port} was replaced by a reload", confidence=None)
            case transcript:
                return transcript
