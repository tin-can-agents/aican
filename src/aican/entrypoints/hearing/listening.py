import logging
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican.configuration.reload import kept
from aican.entrypoints.adapters import tables_changed
from aican.entrypoints.hearing.hearing import (
    Detecting,
    Judging,
    opened_transcriber,
    opened_turn_detector,
    opened_voice_detector,
    refusal_of,
)
from aican.entrypoints.lifecycle import Switched, draining_of, switched
from aican.features.hearing.abilities.listen.domain.heard import Turn
from aican.features.hearing.abilities.listen.domain.voicing import Voicing
from aican.features.hearing.abilities.listen.implementation.listen import Ears, Tuning
from aican.features.hearing.domain.utterance import UtteranceRules

if TYPE_CHECKING:
    from collections.abc import Mapping
    from contextlib import AsyncExitStack

    from aican_kernel.adapter import Publish
    from aican_kernel.bus import Bus
    from aican_transcriber.ports import Transcriber
    from aican_turn_detector.ports import TurnDetector
    from aican_voice_detector.ports import VoiceDetector

    from aican.configuration.settings import Settings

logger = logging.getLogger(__name__)


def _voicing(settings: Settings, detector: VoiceDetector) -> Voicing:
    return Voicing(volume_threshold=settings.voice_activity.volume_threshold, probability=detector.threshold)


def _rules(settings: Settings, turn: TurnDetector) -> UtteranceRules:
    voice_activity = settings.voice_activity
    return UtteranceRules(
        silence=settings.end_of_turn.silence,
        longest=voice_activity.longest,
        shortest_voice=voice_activity.shortest_voice,
        preroll=voice_activity.preroll,
        barge_in=voice_activity.barge_in,
        barge_window=voice_activity.barge_window,
        voice_lag=voice_activity.voice_lag,
        short_pause=turn.short_pause,
        unfinished_silence=turn.unfinished_silence,
    )


def _threshold(turn: TurnDetector) -> float:
    return math.inf if turn.threshold is None else turn.threshold


@dataclass(frozen=True, slots=True, kw_only=True)
class HearingPorts:
    detector: Switched[VoiceDetector]
    turn: Switched[TurnDetector]
    recognizer: Switched[Transcriber]

    def attributes(self) -> Mapping[str, str | float | bool]:
        return {**self.turn.current.attributes, **self.recognizer.current.attributes}


async def entered_ports(adapters: AsyncExitStack, settings: Settings, bus: Bus) -> HearingPorts:
    return HearingPorts(
        detector=await adapters.enter_async_context(
            switched(
                opened_voice_detector(settings.voice_activity, bus.publish), draining_of(settings, "voice_activity")
            )
        ),
        turn=await adapters.enter_async_context(
            switched(opened_turn_detector(settings.end_of_turn, bus.publish), draining_of(settings, "end_of_turn"))
        ),
        recognizer=await adapters.enter_async_context(
            switched(
                opened_transcriber(settings.speech_recognition, bus.publish),
                draining_of(settings, "speech_recognition"),
            )
        ),
    )


def ears_of(settings: Settings, rate: int, ports: HearingPorts) -> Ears:
    return Ears(
        detector=Detecting(switch=ports.detector, rate=rate),
        voicing=_voicing(settings, ports.detector.current),
        rules=_rules(settings, ports.turn.current),
        rate=rate,
        turn=Turn(judge=Judging(switch=ports.turn, rate=rate), threshold=_threshold(ports.turn.current)),
    )


def tuning_of(settings: Settings, ports: HearingPorts) -> Tuning:
    return Tuning(
        voicing=_voicing(settings, ports.detector.current),
        rules=_rules(settings, ports.turn.current),
        turn_threshold=_threshold(ports.turn.current),
    )


async def _rebuild_voice_detector(
    ports: HearingPorts, running: Settings, settings: Settings, publish: Publish
) -> Settings:
    if not tables_changed(running.voice_activity, settings.voice_activity):
        return settings
    try:
        await ports.detector.switch(opened_voice_detector(settings.voice_activity, publish))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the voice detector is kept, the new one could not start: %s", error)
        return kept(settings, running, "voice_activity")
    logger.info("voice detector rebuilt: %s", settings.voice_activity.adapter)
    return settings


async def _rebuild_turn_detector(
    ports: HearingPorts, running: Settings, settings: Settings, publish: Publish
) -> Settings:
    if not tables_changed(running.end_of_turn, settings.end_of_turn):
        refusal = refusal_of(ports.turn.current, settings.end_of_turn.silence)
        if refusal is None:
            return settings
        logger.warning("the end of turn is kept: %s", refusal)
        return kept(settings, running, "end_of_turn")
    try:
        await ports.turn.switch(opened_turn_detector(settings.end_of_turn, publish))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the turn detector is kept, the new one could not start: %s", error)
        return kept(settings, running, "end_of_turn")
    logger.info("turn detector rebuilt: %s", settings.end_of_turn.adapter)
    return settings


async def _rebuild_transcriber(
    ports: HearingPorts, running: Settings, settings: Settings, publish: Publish
) -> Settings:
    if not tables_changed(running.speech_recognition, settings.speech_recognition):
        return settings
    try:
        await ports.recognizer.switch(opened_transcriber(settings.speech_recognition, publish))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the speech recognizer is kept, the new one could not start: %s", error)
        return kept(settings, running, "speech_recognition")
    logger.info("speech recognizer rebuilt: %s", settings.speech_recognition.adapter)
    return settings


async def rebuilt_hearing(ports: HearingPorts, running: Settings, settings: Settings, publish: Publish) -> Settings:
    voiced = await _rebuild_voice_detector(ports, running, settings, publish)
    judged = await _rebuild_turn_detector(ports, running, voiced, publish)
    return await _rebuild_transcriber(ports, running, judged, publish)
