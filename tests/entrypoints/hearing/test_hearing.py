import logging
from collections.abc import Mapping
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, override

import anyio
import pytest
from aican_kernel.events import Event, Failed, Ready, Starting, Stopped
from aican_testing.samples import silence
from aican_transcriber.ports import Transcriber
from aican_transcriber.transcript import Transcript
from aican_turn_detector.ports import TurnDetector
from aican_voice_detector.ports import VoiceDetector

from aican.configuration.settings import EndOfTurnSettings, SpeechRecognitionSettings, VoiceActivitySettings
from aican.entrypoints.hearing.hearing import (
    Detecting,
    Judging,
    Recognizing,
    end_of_turn_of,
    opened_transcriber,
    opened_turn_detector,
    opened_voice_detector,
    refusal_of,
)
from aican.entrypoints.lifecycle import Draining, switched
from aican.features.conversation.domain.end_of_turn import Combination, EndOfTurn, EndRule

pytestmark = pytest.mark.anyio

RATE: Final = 48_000
TINY_REVISION: Final = (
    (Path(__file__).parents[2] / "fixtures" / "whisper_tiny.revision").read_text(encoding="utf-8").strip()
)

DRAINING = Draining(port="speech_recognition", after=60.0)


class Published(list[Event]):
    async def __call__(self, event: Event, /) -> None:
        self.append(event)


@dataclass(frozen=True, slots=True, kw_only=True)
class Pauses:
    short_pause: float | None = None
    unfinished_silence: float | None = None
    threshold: float | None = None

    @property
    def attributes(self) -> Mapping[str, str | float | bool]:
        return {}

    def probability(self, pcm: bytes, rate: int, /) -> float:
        return len(pcm) / rate


@dataclass(frozen=True, slots=True, kw_only=True)
class Voice:
    threshold: float = 0.5

    def probability(self, pcm: bytes, rate: int, /) -> float:
        return len(pcm) / rate / 100


@dataclass(frozen=True, slots=True)
class Words:
    words: str

    @property
    def attributes(self) -> Mapping[str, str]:
        return {}

    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return Transcript(text=self.words, scores=f"{len(pcm)} bytes at {rate} Hz in {language}")


def detecting(port: VoiceDetector) -> AbstractAsyncContextManager[VoiceDetector]:
    return nullcontext(port)


def judging(port: TurnDetector) -> AbstractAsyncContextManager[TurnDetector]:
    return nullcontext(port)


def recognizing(port: Transcriber) -> AbstractAsyncContextManager[Transcriber]:
    return nullcontext(port)


def end_of_turn(silence: float, adapter: str = "smart_turn", **table: float) -> EndOfTurnSettings:
    return EndOfTurnSettings.model_validate({"adapter": adapter, "silence": silence, adapter: table})


def test_the_end_of_turn_takes_the_rules_of_the_settings() -> None:
    settings = EndOfTurnSettings.model_validate(
        {
            "settle": 1.5,
            "combine": "all_agree",
            "rules": [{"silence": 2.0, "turn_probability": 0.9, "complete_text": True}, {"silence": 1.0}],
        }
    )
    assert end_of_turn_of(settings) == EndOfTurn(
        rules=(
            EndRule(silence=2.0, turn_probability=0.9, complete_text=True),
            EndRule(silence=1.0, turn_probability=None, complete_text=False),
        ),
        combine=Combination.ALL_AGREE,
        settle=1.5,
    )


def test_a_pause_shorter_than_the_silence_is_accepted() -> None:
    assert refusal_of(Pauses(short_pause=0.2, unfinished_silence=2.0), 0.8) is None


def test_a_detector_with_no_pause_is_accepted() -> None:
    assert refusal_of(Pauses(), 0.8) is None


def test_a_short_pause_as_long_as_the_silence_is_refused() -> None:
    assert (
        refusal_of(Pauses(short_pause=0.8, unfinished_silence=2.0), 0.8) == "short_pause must be shorter than silence"
    )


def test_an_unfinished_silence_no_longer_than_the_silence_is_refused() -> None:
    assert (
        refusal_of(Pauses(short_pause=0.2, unfinished_silence=0.8), 0.8)
        == "unfinished_silence must be longer than silence"
    )


async def test_the_voice_detector_the_settings_name_is_opened_with_its_lifecycle_told() -> None:
    published = Published()
    async with opened_voice_detector(VoiceActivitySettings(), published) as detector:
        threshold = detector.threshold
    assert (threshold, [type(each) for each in published]) == (0.5, [Starting, Ready, Stopped])


async def test_the_voice_detector_takes_the_table_of_its_adapter() -> None:
    settings = VoiceActivitySettings.model_validate({"silero": {"voice_probability": 0.7}})
    async with opened_voice_detector(settings, Published()) as detector:
        assert detector.threshold == 0.7


async def test_a_voice_detector_that_is_not_installed_cannot_be_opened() -> None:
    with pytest.raises(LookupError, match="webrtc"):
        _ = opened_voice_detector(VoiceActivitySettings(adapter="webrtc"), Published())


async def test_the_turn_detector_that_ends_by_silence_asks_for_no_early_judgement() -> None:
    async with opened_turn_detector(EndOfTurnSettings(), Published()) as detector:
        assert (detector.short_pause, detector.threshold) == (None, None)


async def test_the_turn_detector_takes_the_table_of_its_adapter() -> None:
    async with opened_turn_detector(end_of_turn(0.8, turn_threshold=0.7), Published()) as detector:
        assert detector.threshold == 0.7


async def test_a_turn_detector_whose_pause_does_not_fit_the_silence_is_not_opened() -> None:
    published = Published()
    with pytest.raises(ValueError, match="short_pause must be shorter than silence"):
        async with opened_turn_detector(end_of_turn(0.1), published):
            pass
    assert [type(each) for each in published] == [Starting, Failed, Stopped]


async def test_a_transcriber_that_is_not_installed_cannot_be_opened() -> None:
    with pytest.raises(LookupError, match="whisper"):
        _ = opened_transcriber(SpeechRecognitionSettings(adapter="whisper"), Published())


async def test_the_transcriber_the_settings_name_is_opened_with_its_lifecycle_told() -> None:
    published = Published()
    settings = SpeechRecognitionSettings.model_validate(
        {"faster_whisper": {"model": "tiny", "revision": TINY_REVISION, "device": "cpu", "compute_type": "int8"}}
    )
    async with opened_transcriber(settings, published) as recognizer:
        transcript = await recognizer.recognize(silence(1.0), rate=RATE, language="en")
    assert (isinstance(transcript.text, str), [type(each) for each in published]) == (True, [Starting, Ready, Stopped])


async def test_the_voice_is_scored_by_the_detector_the_switch_holds_now() -> None:
    async with switched(detecting(Voice()), DRAINING) as switch:
        assert Detecting(switch=switch, rate=RATE)(bytes(RATE * 2)) == 0.02


async def test_the_detector_that_takes_over_scores_the_voice_after_the_switch() -> None:
    async with switched(detecting(Voice()), DRAINING) as switch:
        await switch.switch(detecting(Voice(threshold=0.9)))
        assert switch.current.threshold == 0.9


async def test_the_end_of_turn_is_judged_by_the_detector_the_switch_holds_and_the_time_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async with switched(judging(Pauses()), DRAINING) as switch:
        with caplog.at_level(logging.INFO):
            probability = Judging(switch=switch, rate=RATE)(bytes(RATE * 2))
    assert (probability, "end of turn judged in" in caplog.text) == (2.0, True)


async def test_the_sentence_is_recognized_by_the_recognizer_the_switch_holds_now() -> None:
    async with switched(recognizing(Words("hello")), DRAINING) as switch:
        transcript = await Recognizing(switch=switch).recognize(bytes(4), rate=RATE, language="fr")
    assert (transcript.text, transcript.scores) == ("hello", f"4 bytes at {RATE} Hz in fr")


@dataclass(frozen=True, slots=True)
class Hanging(Words):
    reached: anyio.Event = field(default_factory=anyio.Event)

    @override
    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        self.reached.set()
        await anyio.sleep_forever()
        return await super().recognize(pcm, rate=rate, language=language)


async def recognized_while_replaced() -> list[Transcript]:
    transcripts: list[Transcript] = []
    hurried = Draining(port="speech_recognition", after=0.01)
    hanging = Hanging("never")
    async with (
        switched(nullcontext[Transcriber](hanging), hurried) as switch,
        anyio.create_task_group() as tasks,
    ):

        async def recognized() -> None:
            transcripts.append(await Recognizing(switch=switch).recognize(bytes(4), rate=RATE, language="fr"))

        _ = tasks.start_soon(recognized)
        await hanging.reached.wait()
        await switch.switch(recognizing(Words("hello")))
    return transcripts


async def test_a_sentence_cut_by_a_reload_past_the_delay_is_heard_as_nothing() -> None:
    assert await recognized_while_replaced() == [
        Transcript(text="", scores="cut: the speech_recognition was replaced by a reload")
    ]
