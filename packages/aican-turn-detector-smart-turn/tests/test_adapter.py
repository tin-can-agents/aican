import os
import wave
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import cast

import numpy as np
import numpy.typing as npt
import onnxruntime as ort
import pytest
from aican_kernel.adapter import Section
from aican_kernel.launches import Launch
from aican_kernel.problems import Category
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.launch_conformance import LaunchConformance
from aican_testing.turn_detector_conformance import TurnDetectorConformance
from aican_turn_detector_smart_turn.adapter import LAUNCH, SmartTurnDetectorAdapter
from aican_turn_detector_smart_turn.implementation.onnx.engine import Runtime, SmartTurnDetector, opened_detector

pytestmark = pytest.mark.anyio

RATE = 48000
FIXTURES = next(folder for parent in Path(__file__).parents if (folder := parent / "tests" / "fixtures").is_dir())


def downloaded(repo_id: str, filename: str, /, *, revision: str) -> str:
    return f"{repo_id}/{revision}/{filename}"


@dataclass(frozen=True, slots=True)
class FakeSession:
    path: str

    def run(
        self, output_names: None, input_feed: Mapping[str, npt.NDArray[np.float32]]
    ) -> Sequence[npt.NDArray[np.float32]]:
        assert output_names is None
        return [np.full((len(input_feed["input_features"]), 1), 0.75, dtype=np.float32)]


def started(path: str, /, *, sess_options: ort.SessionOptions, providers: list[str]) -> FakeSession:
    assert (sess_options.inter_op_num_threads, providers) == (1, ["CPUExecutionProvider"])
    return FakeSession(path)


RUNTIME = Runtime(hf_hub_download=downloaded, session=started)


def adapter_of_a_fake() -> SmartTurnDetectorAdapter:
    return SmartTurnDetectorAdapter(engine=lambda: partial(opened_detector, RUNTIME))


class TestSmartTurnConforms(TurnDetectorConformance, AdapterConformance):
    @pytest.fixture
    def turn_detector_adapter(self) -> SmartTurnDetectorAdapter:
        return adapter_of_a_fake()

    @pytest.fixture
    def turn_detector_section(self) -> Section:
        return {"turn_threshold": 0.6}

    @pytest.fixture
    def adapter(self, turn_detector_adapter: SmartTurnDetectorAdapter) -> SmartTurnDetectorAdapter:
        return turn_detector_adapter

    @pytest.fixture
    def section(self, turn_detector_section: Section) -> Section:
        return turn_detector_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


@pytest.mark.integration
class TestTheRealSmartTurnConforms(TestSmartTurnConforms):
    @pytest.fixture
    def turn_detector_adapter(self) -> SmartTurnDetectorAdapter:
        return SmartTurnDetectorAdapter()


class TestTheSmartTurnLaunchConforms(LaunchConformance):
    @pytest.fixture
    def launch(self) -> Launch:
        return LAUNCH


def test_the_runtime_is_launched_with_its_telemetry_off() -> None:
    assert LAUNCH.variables({}) == {"ORT_DISABLE_TELEMETRY": "1"}


def test_the_tests_run_with_the_telemetry_of_the_runtime_off() -> None:
    assert LAUNCH.variables(os.environ) == {}


def test_the_schema_describes_every_setting() -> None:
    assert sorted(cast("dict[str, object]", SmartTurnDetectorAdapter().schema["properties"])) == [
        "file",
        "model",
        "revision",
        "short_pause",
        "turn_threshold",
        "unfinished_silence",
    ]


def test_every_problem_of_a_section_is_told_with_its_key() -> None:
    problems = SmartTurnDetectorAdapter().problems({"turn_threshold": "high", "volume": 1})
    assert sorted((problem.detail, problem.category) for problem in problems) == [
        ("turn_threshold", Category.COULD_NOT_START),
        ("volume", Category.COULD_NOT_START),
    ]


def test_a_section_with_no_problem_gives_none() -> None:
    assert SmartTurnDetectorAdapter().problems({}) == []


def test_it_is_available_everywhere() -> None:
    assert SmartTurnDetectorAdapter().available()


async def test_the_detector_it_opens_holds_the_pauses_and_the_threshold_of_its_section() -> None:
    section = {"short_pause": 0.3, "unfinished_silence": 2.5, "turn_threshold": 0.7}
    async with adapter_of_a_fake().opened(section, context("end_of_turn")) as detector:
        assert (detector.short_pause, detector.unfinished_silence, detector.threshold) == (0.3, 2.5, 0.7)
        assert detector.attributes == {"aican.hearing.smart_turn": True, "aican.hearing.turn_threshold": 0.7}


async def test_the_model_is_downloaded_at_the_revision_of_the_section() -> None:
    section = {"model": "someone/a-model", "file": "a.onnx", "revision": "v1"}
    async with adapter_of_a_fake().opened(section, context("end_of_turn")) as detector:
        assert detector == replace(
            cast("SmartTurnDetector", detector), session=FakeSession("someone/a-model/v1/a.onnx")
        )


async def test_the_probability_is_the_one_of_the_model() -> None:
    async with adapter_of_a_fake().opened({}, context("end_of_turn")) as detector:
        assert detector.probability(bytes(RATE), RATE) == 0.75


def speech() -> bytes:
    with wave.open(str(FIXTURES / "speech.wav"), "rb") as recording:
        return recording.readframes(recording.getnframes())


@pytest.mark.integration
async def test_a_whole_sentence_is_a_finished_turn() -> None:
    async with SmartTurnDetectorAdapter().opened({}, context("end_of_turn")) as detector:
        assert detector.probability(speech(), RATE) > 0.5
