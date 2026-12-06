from collections.abc import Iterable
from pathlib import Path
from typing import cast

import anyio
import numpy as np
import numpy.typing as npt
import pytest
from aican_kernel.adapter import Context, Section
from aican_kernel.bus import Bus
from aican_kernel.events import Failed
from aican_kernel.problems import Category
from aican_testing.samples import silence
from aican_testing.transcriber_conformance import TranscriberConformance
from aican_transcriber_faster_whisper.adapter import FasterWhisperRecognizerAdapter
from aican_transcriber_faster_whisper.engine import FasterWhisper, Segment
from aican_transcriber_faster_whisper.recognizer import Reporting

pytestmark = pytest.mark.anyio

TINY_REVISION = (
    (Path(__file__).parents[3] / "tests" / "fixtures" / "whisper_tiny.revision").read_text(encoding="utf-8").strip()
)
TINY: Section = {"model": "tiny", "revision": TINY_REVISION, "device": "cpu", "compute_type": "int8"}


class TestFasterWhisperConforms(TranscriberConformance):
    @pytest.fixture
    def transcriber_adapter(self) -> FasterWhisperRecognizerAdapter:
        return FasterWhisperRecognizerAdapter()

    @pytest.fixture
    def transcriber_section(self) -> Section:
        return TINY


class Broken:
    def transcribe(self, audio: npt.NDArray[np.float32], **_options: object) -> tuple[Iterable[Segment], object]:
        message = f"the model fell over on {audio.size} samples"
        raise RuntimeError(message)


def test_the_schema_describes_every_setting() -> None:
    assert sorted(cast("dict[str, object]", FasterWhisperRecognizerAdapter().schema["properties"])) == [
        "compute_type",
        "device",
        "model",
        "revision",
    ]


def test_every_problem_of_a_section_is_told_with_its_key() -> None:
    problems = FasterWhisperRecognizerAdapter().problems({"device": "tpu", "beam_size": 5})
    assert sorted((problem.detail, problem.category) for problem in problems) == [
        ("beam_size", Category.COULD_NOT_START),
        ("device", Category.COULD_NOT_START),
    ]


def test_a_section_with_no_problem_gives_none() -> None:
    assert FasterWhisperRecognizerAdapter().problems({}) == []


def test_it_is_available_everywhere() -> None:
    assert FasterWhisperRecognizerAdapter().available()


async def test_a_sentence_it_cannot_transcribe_is_told_on_the_bus_and_raised() -> None:
    bus = Bus(buffer=8)
    told = Context(brick="speech_recognition", clock=anyio.current_time, publish=bus.publish)
    recognizer = Reporting(recognizer=FasterWhisper(Broken()), context=told, model="tiny")
    async with bus.subscribed(Failed) as failures:
        with pytest.raises(RuntimeError, match="fell over"):
            _ = await recognizer.recognize(silence(1.0), rate=48000, language="en")
        failure = failures.receive_nowait()
    assert (failure.brick, failure.problem.category, failure.problem.detail) == (
        "speech_recognition",
        Category.STOPPED_WHILE_RUNNING,
        "RuntimeError: the model fell over on 16000 samples",
    )


async def test_a_recognizer_that_works_tells_nothing() -> None:
    bus = Bus(buffer=8)
    told = Context(brick="speech_recognition", clock=anyio.current_time, publish=bus.publish)
    async with bus.subscribed(Failed) as failures, FasterWhisperRecognizerAdapter().opened(TINY, told) as recognizer:
        _ = await recognizer.recognize(silence(1.0), rate=48000, language="en")
        assert recognizer.attributes == {"aican.whisper.model": "tiny"}
        with pytest.raises(anyio.WouldBlock):
            _ = failures.receive_nowait()
