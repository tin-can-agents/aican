import os
import wave
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import cast

import numpy as np
import numpy.typing as npt
import onnxruntime as ort
import pytest
from aican_audio.pcm import from_float
from aican_kernel.adapter import Section
from aican_kernel.launches import Launch
from aican_kernel.problems import Category
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.launch_conformance import LaunchConformance
from aican_testing.voice_detector_conformance import VoiceDetectorConformance
from aican_voice_detector_silero.adapter import LAUNCH, SileroVoiceDetectorAdapter
from aican_voice_detector_silero.implementation.onnx.engine import Runtime, SileroDetector, opened_detector, start
from aican_voice_detector_silero.settings import SileroSettings

pytestmark = pytest.mark.anyio

RATE = 48000
PACKET_BYTES = 960 * 2
THRESHOLD = 0.5
FIXTURES = next(folder for parent in Path(__file__).parents if (folder := parent / "tests" / "fixtures").is_dir())


def retrieved(url: str, /, *, known_hash: str, progressbar: bool) -> str:
    assert not progressbar
    return f"{url} {known_hash}"


@dataclass(frozen=True, slots=True)
class FakeSession:
    path: str
    inputs: list[npt.NDArray[np.float32] | npt.NDArray[np.int64]] = field(default_factory=list)

    def run(
        self, output_names: None, input_feed: Mapping[str, npt.NDArray[np.float32] | npt.NDArray[np.int64]]
    ) -> Sequence[npt.NDArray[np.float32]]:
        assert output_names is None
        self.inputs.append(input_feed["input"])
        return [np.array([[1 / len(self.inputs)]], dtype=np.float32), np.zeros((2, 1, 128), dtype=np.float32)]


def started(path: str, /, *, sess_options: ort.SessionOptions, providers: list[str]) -> FakeSession:
    assert (sess_options.inter_op_num_threads, providers) == (1, ["CPUExecutionProvider"])
    return FakeSession(path)


RUNTIME = Runtime(retrieve=retrieved, session=started)


def adapter_of_a_fake() -> SileroVoiceDetectorAdapter:
    return SileroVoiceDetectorAdapter(engine=lambda: partial(opened_detector, RUNTIME))


class TestSileroConforms(VoiceDetectorConformance, AdapterConformance):
    @pytest.fixture
    def voice_detector_adapter(self) -> SileroVoiceDetectorAdapter:
        return adapter_of_a_fake()

    @pytest.fixture
    def voice_detector_section(self) -> Section:
        return {"voice_probability": 0.6}

    @pytest.fixture
    def adapter(self, voice_detector_adapter: SileroVoiceDetectorAdapter) -> SileroVoiceDetectorAdapter:
        return voice_detector_adapter

    @pytest.fixture
    def section(self, voice_detector_section: Section) -> Section:
        return voice_detector_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


@pytest.mark.integration
class TestTheRealSileroConforms(TestSileroConforms):
    @pytest.fixture
    def voice_detector_adapter(self) -> SileroVoiceDetectorAdapter:
        return SileroVoiceDetectorAdapter()


class TestTheSileroLaunchConforms(LaunchConformance):
    @pytest.fixture
    def launch(self) -> Launch:
        return LAUNCH


def test_the_runtime_is_launched_with_its_telemetry_off() -> None:
    assert LAUNCH.variables({}) == {"ORT_DISABLE_TELEMETRY": "1"}


def test_the_tests_run_with_the_telemetry_of_the_runtime_off() -> None:
    assert LAUNCH.variables(os.environ) == {}


def test_a_section_with_no_problem_gives_none() -> None:
    assert SileroVoiceDetectorAdapter().problems({"voice_probability": 0.7}) == []


@pytest.mark.parametrize("key", ["url", "hash", "voice_probability"])
def test_the_schema_describes_every_setting(key: str) -> None:
    assert key in cast("dict[str, object]", SileroVoiceDetectorAdapter().schema["properties"])


def test_every_problem_of_a_section_is_told_with_its_key() -> None:
    problems = SileroVoiceDetectorAdapter().problems({"voice_probability": "high", "volume": 1})
    assert sorted((problem.detail, problem.category) for problem in problems) == [
        ("voice_probability", Category.COULD_NOT_START),
        ("volume", Category.COULD_NOT_START),
    ]


def test_it_is_available_everywhere() -> None:
    assert SileroVoiceDetectorAdapter().available()


async def test_the_detector_it_opens_holds_the_threshold_of_its_section() -> None:
    async with adapter_of_a_fake().opened({"voice_probability": 0.7}, context("voice_activity")) as detector:
        assert detector.threshold == 0.7


async def test_the_model_is_downloaded_from_its_address_and_must_match_its_hash() -> None:
    section = {"url": "https://example.org/silero.onnx", "hash": "sha256:00"}
    async with adapter_of_a_fake().opened(section, context("voice_activity")) as detector:
        assert cast("SileroDetector", detector).session == FakeSession("https://example.org/silero.onnx sha256:00")


def speech() -> bytes:
    with wave.open(str(FIXTURES / "speech.wav"), "rb") as recording:
        return recording.readframes(recording.getnframes())


def packets(pcm: bytes) -> list[bytes]:
    return [pcm[start : start + PACKET_BYTES] for start in range(0, len(pcm) - PACKET_BYTES + 1, PACKET_BYTES)]


def probabilities(pcm: bytes) -> list[float]:
    settings = SileroSettings()
    detector = start(str(settings.url), settings.hash, THRESHOLD)
    return [detector.probability(packet, RATE) for packet in packets(pcm)]


def decisions(pcm: bytes) -> list[bool]:
    return [probability >= THRESHOLD for probability in probabilities(pcm)]


def white_noise() -> bytes:
    return from_float(np.random.default_rng(1).normal(0, 0.3, RATE * 3).astype(np.float32))


def engine_hum() -> bytes:
    time = np.arange(RATE * 3) / RATE
    sawtooth = 2 * ((time * 90) % 1) - 1
    rumble = np.random.default_rng(2).normal(0, 0.1, time.size)
    return from_float((0.5 * sawtooth + rumble).astype(np.float32))


@pytest.mark.integration
def test_silence_is_not_voice() -> None:
    assert not any(decisions(bytes(RATE * 2 * 2)))


@pytest.mark.integration
def test_white_noise_is_not_voice() -> None:
    assert not any(decisions(white_noise()))


@pytest.mark.integration
def test_engine_hum_never_adds_up_to_half_a_second_of_voice() -> None:
    assert sum(decisions(engine_hum())) * 0.02 < 0.5


@pytest.mark.integration
def test_speech_is_voice() -> None:
    assert any(decisions(speech()))


@pytest.mark.integration
def test_silero_v6_hears_voice_in_96_of_the_131_packets_of_the_recording() -> None:
    assert sum(decisions(speech())) == 96
