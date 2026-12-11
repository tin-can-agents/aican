import logging
import math
from contextlib import AbstractAsyncContextManager, AsyncExitStack, nullcontext
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

import pytest
from aican_kernel.bus import Bus
from aican_transcriber.ports import Transcriber
from aican_transport.audio import RATE
from aican_turn_detector.ports import TurnDetector
from aican_voice_detector.ports import VoiceDetector

from aican.configuration.settings import Settings
from aican.entrypoints.hearing.listening import HearingPorts, ears_of, entered_ports, rebuilt_hearing, tuning_of
from aican.entrypoints.lifecycle import switched
from aican.features.hearing.abilities.listen.domain.voicing import Voicing
from aican.features.hearing.abilities.listen.implementation.listen import Tuning
from aican.features.hearing.domain.utterance import UtteranceRules
from tests.entrypoints.conftest import DRAINING, Loud, SettingsOf, Silences, Words

pytestmark = pytest.mark.anyio

TINY_REVISION: Final = (
    (Path(__file__).parents[2] / "fixtures" / "whisper_tiny.revision").read_text(encoding="utf-8").strip()
)
TINY: Final = {"faster_whisper": {"model": "tiny", "revision": TINY_REVISION, "device": "cpu", "compute_type": "int8"}}


def detecting(port: VoiceDetector) -> AbstractAsyncContextManager[VoiceDetector]:
    return nullcontext(port)


def judging(port: TurnDetector) -> AbstractAsyncContextManager[TurnDetector]:
    return nullcontext(port)


def recognizing(port: Transcriber) -> AbstractAsyncContextManager[Transcriber]:
    return nullcontext(port)


LOUD: Final = Loud()
SILENCES: Final = Silences()
WORDS: Final = Words()


async def entered(adapters: AsyncExitStack, turn: TurnDetector = SILENCES) -> HearingPorts:
    return HearingPorts(
        detector=await adapters.enter_async_context(switched(detecting(LOUD), DRAINING)),
        turn=await adapters.enter_async_context(switched(judging(turn), DRAINING)),
        recognizer=await adapters.enter_async_context(switched(recognizing(WORDS), DRAINING)),
    )


async def test_the_detectors_and_the_transcriber_of_the_settings_are_entered_with_what_the_run_tells_of_them(
    settings_of: SettingsOf,
) -> None:
    settings = settings_of(speech_recognition=TINY)
    async with AsyncExitStack() as adapters:
        ports = await entered_ports(adapters, settings, Bus(buffer=16))
        attributes = ports.attributes()
        assert attributes == {**ports.turn.current.attributes, **ports.recognizer.current.attributes}


async def test_the_ears_score_the_voice_with_the_detector_in_place(settings_of: SettingsOf) -> None:
    async with AsyncExitStack() as adapters:
        ears = ears_of(settings_of(), RATE, await entered(adapters))
        assert ears.detector(b"") == 1.0


async def test_the_ears_judge_a_turn_by_the_threshold_of_the_detector_in_place(settings_of: SettingsOf) -> None:
    async with AsyncExitStack() as adapters:
        ears = ears_of(settings_of(), RATE, await entered(adapters))
        assert ears.turn is not None
        assert (ears.turn.judge(b""), ears.turn.threshold) == (1.0, 0.6)


async def test_the_listening_is_tuned_by_the_settings_and_the_detectors(settings_of: SettingsOf) -> None:
    settings = settings_of()
    voice = settings.voice_activity
    async with AsyncExitStack() as adapters:
        tuning = tuning_of(settings, await entered(adapters))
    assert tuning == Tuning(
        voicing=Voicing(volume_threshold=voice.volume_threshold, probability=0.5),
        rules=UtteranceRules(
            silence=settings.end_of_turn.silence,
            longest=voice.longest,
            shortest_voice=voice.shortest_voice,
            preroll=voice.preroll,
            barge_in=voice.barge_in,
            barge_window=voice.barge_window,
            voice_lag=voice.voice_lag,
            short_pause=0.2,
            unfinished_silence=2.0,
        ),
        turn_threshold=0.6,
    )


async def test_a_detector_without_a_threshold_never_ends_a_turn_early(settings_of: SettingsOf) -> None:
    async with AsyncExitStack() as adapters:
        tuning = tuning_of(settings_of(), await entered(adapters, replace(SILENCES, threshold=None)))
    assert tuning.turn_threshold == math.inf


@dataclass(frozen=True, slots=True, kw_only=True)
class Reloaded:
    settings: Settings
    kept: tuple[bool, bool, bool]


async def reloaded(running: Settings, loaded: Settings) -> Reloaded:
    async with AsyncExitStack() as adapters:
        ports = await entered(adapters)
        taken = await rebuilt_hearing(ports, running, loaded, Bus(buffer=16).publish)
        kept = (ports.detector.current is LOUD, ports.turn.current is SILENCES, ports.recognizer.current is WORDS)
        return Reloaded(settings=taken, kept=kept)


async def test_the_hearing_is_left_alone_when_no_adapter_changed(settings_of: SettingsOf) -> None:
    loaded = settings_of(end_of_turn={"silence": 1.0})
    assert await reloaded(settings_of(), loaded) == Reloaded(settings=loaded, kept=(True, True, True))


async def test_the_voice_detector_is_rebuilt_when_its_table_changed(settings_of: SettingsOf) -> None:
    loaded = settings_of(voice_activity={"silero": {"voice_probability": 0.7}})
    assert await reloaded(settings_of(), loaded) == Reloaded(settings=loaded, kept=(False, True, True))


async def test_the_turn_detector_is_rebuilt_when_its_adapter_changed(settings_of: SettingsOf) -> None:
    running = settings_of(end_of_turn={"adapter": "another"})
    loaded = settings_of()
    assert await reloaded(running, loaded) == Reloaded(settings=loaded, kept=(True, False, True))


async def test_the_transcriber_is_rebuilt_when_its_table_changed(settings_of: SettingsOf) -> None:
    loaded = settings_of(speech_recognition=TINY)
    assert await reloaded(settings_of(), loaded) == Reloaded(settings=loaded, kept=(True, True, False))


async def test_hearing_adapters_that_cannot_start_leave_the_running_ones(settings_of: SettingsOf) -> None:
    running = settings_of()
    loaded = settings_of(
        voice_activity={"adapter": "no-such-detector"},
        end_of_turn={"adapter": "no-such-turn"},
        speech_recognition={"adapter": "no-such-transcriber"},
    )
    assert await reloaded(running, loaded) == Reloaded(settings=running, kept=(True, True, True))


async def test_a_silence_the_turn_detector_in_place_cannot_hold_is_refused(
    settings_of: SettingsOf, caplog: pytest.LogCaptureFixture
) -> None:
    running = settings_of()
    with caplog.at_level(logging.WARNING):
        taken = await reloaded(running, settings_of(end_of_turn={"silence": 0.1}))
    assert (taken.settings, "the end of turn is kept: short_pause must be shorter than silence" in caplog.text) == (
        running,
        True,
    )
