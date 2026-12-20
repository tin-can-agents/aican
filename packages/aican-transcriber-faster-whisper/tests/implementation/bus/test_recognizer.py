from dataclasses import dataclass

import anyio
import pytest
from aican_kernel.adapter import Context
from aican_kernel.bus import Bus
from aican_kernel.events import Failed
from aican_kernel.problems import Category
from aican_transcriber.transcript import Transcript
from aican_transcriber_faster_whisper.implementation.bus.recognizer import Reporting

pytestmark = pytest.mark.anyio

BRICK = "speech_recognition"
SOUND = bytes(48000 * 2)


@dataclass(frozen=True)
class Broken:
    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        message = f"the model fell over on {len(pcm)} bytes at {rate} Hz in {language}"
        raise RuntimeError(message)


@dataclass(frozen=True)
class Echoing:
    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return Transcript(text=language, scores=f"{len(pcm)} {rate}", confidence=None)


def told_on(bus: Bus) -> Context:
    return Context(brick=BRICK, clock=anyio.current_time, publish=bus.publish, section=dict)


async def test_a_sentence_it_cannot_transcribe_is_told_on_the_bus_and_raised() -> None:
    bus = Bus(buffer=8)
    recognizer = Reporting(recognizer=Broken(), context=told_on(bus), model="tiny")
    async with bus.subscribed(Failed) as failures:
        with pytest.raises(RuntimeError, match="fell over"):
            _ = await recognizer.recognize(SOUND, rate=48000, language="en")
        failure = failures.receive_nowait()
    assert (failure.brick, failure.problem.category, failure.problem.detail) == (
        BRICK,
        Category.STOPPED_WHILE_RUNNING,
        "RuntimeError: the model fell over on 96000 bytes at 48000 Hz in en",
    )


async def test_a_sentence_transcribed_is_given_as_it_is() -> None:
    recognizer = Reporting(recognizer=Echoing(), context=told_on(Bus(buffer=8)), model="tiny")
    assert await recognizer.recognize(SOUND, rate=48000, language="en") == Transcript(
        text="en", scores="96000 48000", confidence=None
    )


async def test_the_telemetry_is_told_the_model() -> None:
    recognizer = Reporting(recognizer=Echoing(), context=told_on(Bus(buffer=8)), model="tiny")
    assert recognizer.attributes == {"aican.whisper.model": "tiny"}
