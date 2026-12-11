import os
from collections.abc import Iterable
from dataclasses import dataclass
from functools import partial
from typing import cast

import anyio
import numpy as np
import numpy.typing as npt
import pytest
from aican_kernel.adapter import Context, Section
from aican_kernel.bus import Bus
from aican_kernel.events import Failed
from aican_kernel.launches import Launch
from aican_kernel.problems import Category
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.launch_conformance import LaunchConformance
from aican_testing.samples import silence, speech
from aican_testing.transcriber_conformance import TranscriberConformance
from aican_transcriber_faster_whisper.adapter import LAUNCH, FasterWhisperRecognizerAdapter
from aican_transcriber_faster_whisper.implementation.cuda.libraries import cuda_variables
from aican_transcriber_faster_whisper.implementation.whisper.engine import load_whisper

pytestmark = pytest.mark.anyio

TINY: Section = {
    "model": "tiny",
    "revision": "d90ca5fe260221311c53c58e660288d3deb8d356",
    "device": "cpu",
    "compute_type": "int8",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class FakeSegment:
    text: str
    no_speech_prob: float = 0.0
    avg_logprob: float = 0.0


@dataclass(frozen=True, slots=True, kw_only=True)
class FakeModel:
    name: str

    def transcribe(self, audio: npt.NDArray[np.float32], **options: object) -> tuple[Iterable[FakeSegment], object]:
        return [FakeSegment(text=f"{self.name} heard {audio.size} samples")], options


def started(model: str, /, *, revision: str | None, device: str, compute_type: str) -> FakeModel:
    return FakeModel(name=f"{model} {revision} {device} {compute_type}")


def adapter_of_a_fake() -> FasterWhisperRecognizerAdapter:
    return FasterWhisperRecognizerAdapter(engine=lambda: partial(load_whisper, started))


class TestFasterWhisperConforms(TranscriberConformance, AdapterConformance):
    @pytest.fixture
    def transcriber_adapter(self) -> FasterWhisperRecognizerAdapter:
        return adapter_of_a_fake()

    @pytest.fixture
    def transcriber_section(self) -> Section:
        return TINY

    @pytest.fixture
    def adapter(self, transcriber_adapter: FasterWhisperRecognizerAdapter) -> FasterWhisperRecognizerAdapter:
        return transcriber_adapter

    @pytest.fixture
    def section(self, transcriber_section: Section) -> Section:
        return transcriber_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


@pytest.mark.integration
class TestTheRealFasterWhisperConforms(TestFasterWhisperConforms):
    @pytest.fixture
    def transcriber_adapter(self) -> FasterWhisperRecognizerAdapter:
        return FasterWhisperRecognizerAdapter()


class TestTheFasterWhisperLaunchConforms(LaunchConformance):
    @pytest.fixture
    def launch(self) -> Launch:
        return LAUNCH


def test_the_runtime_of_the_voice_filter_is_launched_with_its_telemetry_off() -> None:
    assert LAUNCH.variables({})["ORT_DISABLE_TELEMETRY"] == "1"


def test_the_tests_run_with_the_telemetry_of_the_runtime_off() -> None:
    assert "ORT_DISABLE_TELEMETRY" in os.environ


def test_the_libraries_of_cuda_are_still_searched() -> None:
    assert cuda_variables({}).items() <= LAUNCH.variables({}).items()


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


async def test_a_recognizer_that_works_tells_nothing() -> None:
    bus = Bus(buffer=8)
    told = Context(brick="speech_recognition", clock=anyio.current_time, publish=bus.publish)
    async with bus.subscribed(Failed) as failures, adapter_of_a_fake().opened(TINY, told) as recognizer:
        _ = await recognizer.recognize(silence(1.0), rate=48000, language="en")
        assert recognizer.attributes == {"aican.whisper.model": "tiny"}
        with pytest.raises(anyio.WouldBlock):
            _ = failures.receive_nowait()


async def test_the_model_of_the_section_is_the_one_that_transcribes() -> None:
    section = {"model": "tiny", "revision": "v1", "device": "cpu", "compute_type": "int8"}
    async with adapter_of_a_fake().opened(section, context("speech_recognition")) as recognizer:
        transcript = await recognizer.recognize(silence(1.0), rate=48000, language="en")
    assert transcript.text == "tiny v1 cpu int8 heard 16000 samples"


@pytest.mark.integration
async def test_the_real_model_hears_words_in_a_recording_of_speech() -> None:
    async with FasterWhisperRecognizerAdapter().opened(TINY, context("speech_recognition")) as recognizer:
        transcript = await recognizer.recognize(speech(), rate=48000, language="en")
    assert transcript.text
