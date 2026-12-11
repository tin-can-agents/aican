from pathlib import Path
from typing import cast

import anyio
import pytest
from aican_kernel.adapter import Context, Section
from aican_kernel.bus import Bus
from aican_kernel.events import Failed
from aican_kernel.launches import Launch
from aican_kernel.problems import Category
from aican_testing.conformance import AdapterConformance, Settled, said_nothing
from aican_testing.launch_conformance import LaunchConformance
from aican_testing.samples import silence
from aican_testing.transcriber_conformance import TranscriberConformance
from aican_transcriber_faster_whisper.adapter import LAUNCH, FasterWhisperRecognizerAdapter
from aican_transcriber_faster_whisper.implementation.cuda.libraries import cuda_variables

pytestmark = pytest.mark.anyio

FIXTURES = next(folder for parent in Path(__file__).parents if (folder := parent / "tests" / "fixtures").is_dir())
TINY_REVISION = (FIXTURES / "whisper_tiny.revision").read_text(encoding="utf-8").strip()
TINY: Section = {"model": "tiny", "revision": TINY_REVISION, "device": "cpu", "compute_type": "int8"}


class TestFasterWhisperConforms(TranscriberConformance, AdapterConformance):
    @pytest.fixture
    def transcriber_adapter(self) -> FasterWhisperRecognizerAdapter:
        return FasterWhisperRecognizerAdapter()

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


class TestTheFasterWhisperLaunchConforms(LaunchConformance):
    @pytest.fixture
    def launch(self) -> Launch:
        return LAUNCH


def test_the_runtime_of_the_voice_filter_is_launched_with_its_telemetry_off() -> None:
    assert LAUNCH.variables({})["ORT_DISABLE_TELEMETRY"] == "1"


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
    async with bus.subscribed(Failed) as failures, FasterWhisperRecognizerAdapter().opened(TINY, told) as recognizer:
        _ = await recognizer.recognize(silence(1.0), rate=48000, language="en")
        assert recognizer.attributes == {"aican.whisper.model": "tiny"}
        with pytest.raises(anyio.WouldBlock):
            _ = failures.receive_nowait()
