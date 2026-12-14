import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, assert_never

import anyio

from aican.entrypoints.understanding.acknowledgement import request_of
from aican.entrypoints.understanding.text_stages import ordering_of
from aican.features.conversation.domain.turn_taking import (
    Event,
    Ordering,
    PauseAsked,
    ResumeAsked,
    SoundDismissed,
    SpeechEnded,
    SpeechStarted,
    Transcribed,
    VoiceDetected,
)
from aican.features.hearing.abilities.listen.domain.heard import Heard, Speaking, TurnChecked, Utterance, VoiceStarted
from aican.features.hearing.abilities.transcribe.domain.rescue import (
    Begun,
    Dropped,
    Ended,
    Keeping,
    Rescue,
    Said,
    Unheard,
)
from aican.features.hearing.domain.approval import approves
from aican.features.hearing.domain.phrases import is_said
from aican.features.hearing.domain.utterance import Dismissed
from aican.features.understanding.domain.text_stages import through

if TYPE_CHECKING:
    from collections.abc import Callable

    from anyio.abc import ObjectSendStream

    from aican.configuration.language import LanguagePack
    from aican.entrypoints.pipeline import BeforeTheAgent
    from aican.entrypoints.running import Running
    from aican.entrypoints.speaking.speech import Voices
    from aican.features.speaking.abilities.mix.implementation.player import Player

logger = logging.getLogger(__name__)


def _log_hearing(each: TurnChecked, silence: float) -> None:
    match each:
        case TurnChecked(probability=probability, pause=pause, finished=True):
            logger.info(
                "turn finished (p=%.2f) after %.2f s of silence, %.2f s sooner than the silence rule",
                probability,
                pause,
                silence - pause,
            )
        case TurnChecked(probability=probability, pause=pause):
            logger.info("turn not finished (p=%.2f) after %.2f s of silence", probability, pause)
        case _:
            assert_never(each)


async def _route(
    each: Heard,
    events: ObjectSendStream[Event],
    utterances: ObjectSendStream[bytes | Dismissed],
    silence: float,
    player: Player,
) -> None:
    match each:
        case VoiceStarted(at=at):
            player.hear(talking=True)
            await events.send(SpeechStarted(at=at))
        case Speaking(at=at):
            await events.send(VoiceDetected(at=at))
        case Utterance(pcm=pcm, ended=ended, turn_probability=probability):
            player.hear(talking=False)
            await events.send(SpeechEnded(at=ended, turn_probability=probability))
            await utterances.send(pcm)
        case Dismissed():
            player.hear(talking=False)
            await utterances.send(each)
        case TurnChecked():
            _log_hearing(each, silence)
        case _:
            assert_never(each)


KEPT_BECAUSE: Final = {
    Keeping.STOP: "it asks to stop",
    Keeping.YES: "it says the awaited yes",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class HearingSide:
    events: ObjectSendStream[Event]
    utterances: ObjectSendStream[bytes | Dismissed]
    running: Running
    player: Player
    before: BeforeTheAgent
    language: LanguagePack
    voices: Voices
    spoke: Callable[[], None]

    async def heard(self, each: Heard) -> None:
        await _route(each, self.events, self.utterances, self.running.settings.end_of_turn.silence, self.player)

    def _meant(self, text: str, /) -> str | None:
        match through(self.before.stages, text):
            case None:
                return None
            case str() as words:
                return words
            case _:
                return text

    def keeps(self, text: str, /) -> Keeping | None:
        words = self._meant(text)
        if words is None:
            return None
        if self.before.understanding(words).stops:
            return Keeping.STOP
        if self.running.awaiting_yes and approves(words, self.language.ending.yes):
            return Keeping.YES
        return None

    async def told(self, rescue: Rescue, /) -> None:
        match rescue:
            case Begun(at=at):
                await self.events.send(SpeechStarted(at=at))
            case Ended(at=at):
                await self.events.send(SpeechEnded(at=at, turn_probability=None))
            case Said(text=text, keeping=keeping):
                logger.info("kept a dismissed sound, since %s", KEPT_BECAUSE[keeping])
                await self.transcribed(text, None)
            case Dropped(voice=voice, duration=lasted):
                logger.info("dismissed a sound of %.2f s holding %.2f s of voice", lasted, voice)
                await self.events.send(SoundDismissed())
            case Unheard(duration=lasted):
                logger.info("dismissed a loud sound of %.2f s holding no voice", lasted)
            case _:
                assert_never(rescue)

    async def transcribed(self, text: str, confidence: float | None, /) -> None:
        wording = self.language.listening
        if is_said(text, wording.pause):
            await self.events.send(PauseAsked(spoken=True))
        elif is_said(text, wording.resume):
            await self.events.send(ResumeAsked(spoken=True, at=anyio.current_time()))
        else:
            await self._words(text, confidence)

    async def _words(self, text: str, confidence: float | None, /) -> None:
        match through(self.before.stages, text):
            case None:
                await self._send(text, confidence, noise=True, ordered=None)
            case str() as words:
                await self._send(words, confidence, noise=False, ordered=None)
            case reply:
                await self._send(text, confidence, noise=False, ordered=ordering_of(reply))

    async def _send(self, text: str, confidence: float | None, *, noise: bool, ordered: Ordering | None) -> None:
        if not noise:
            self.spoke()
        meaning = None if noise else self.before.understanding.heard(text, confidence)
        stops = meaning is not None and meaning.stops
        answered = meaning is not None and meaning.answers
        approving = not noise and approves(text, self.language.approvals)
        confirming = not noise and approves(text, self.language.ending.yes)
        if not noise and ordered in {None, Ordering.RESUME} and self.running.takes_words:
            request = request_of(text, self.before.route_of, self.voices.engine.fingerprint)
            self.before.acknowledging.current.anticipate(request)
        await self.events.send(
            Transcribed(
                ordered=ordered,
                text=text,
                at=anyio.current_time(),
                noise=noise,
                stops=stops,
                answered=answered,
                approving=approving,
                confirming=confirming,
            )
        )
