import wave
from pathlib import Path
from typing import cast

import numpy as np
import pytest
from aican_audio.pcm import from_float
from aican_kernel.adapter import Section
from aican_kernel.launches import Launch
from aican_kernel.problems import Category
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.launch_conformance import LaunchConformance
from aican_testing.voice_detector_conformance import VoiceDetectorConformance
from aican_voice_detector_silero.adapter import LAUNCH, SileroVoiceDetectorAdapter
from aican_voice_detector_silero.implementation.onnx.engine import opened_detector
from aican_voice_detector_silero.settings import SileroSettings

pytestmark = pytest.mark.anyio

RATE = 48000
PACKET_BYTES = 960 * 2
THRESHOLD = 0.5
FIXTURES = next(folder for parent in Path(__file__).parents if (folder := parent / "tests" / "fixtures").is_dir())


class TestSileroConforms(VoiceDetectorConformance, AdapterConformance):
    @pytest.fixture
    def voice_detector_adapter(self) -> SileroVoiceDetectorAdapter:
        return SileroVoiceDetectorAdapter()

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


class TestTheSileroLaunchConforms(LaunchConformance):
    @pytest.fixture
    def launch(self) -> Launch:
        return LAUNCH


def test_the_runtime_is_launched_with_its_telemetry_off() -> None:
    assert LAUNCH.variables({}) == {"ORT_DISABLE_TELEMETRY": "1"}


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
    async with SileroVoiceDetectorAdapter().opened({"voice_probability": 0.7}, context("voice_activity")) as detector:
        assert detector.threshold == 0.7


def speech() -> bytes:
    with wave.open(str(FIXTURES / "speech.wav"), "rb") as recording:
        return recording.readframes(recording.getnframes())


def packets(pcm: bytes) -> list[bytes]:
    return [pcm[start : start + PACKET_BYTES] for start in range(0, len(pcm) - PACKET_BYTES + 1, PACKET_BYTES)]


def probabilities(pcm: bytes) -> list[float]:
    settings = SileroSettings()
    detector = opened_detector(str(settings.url), settings.hash, THRESHOLD)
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


def test_silence_is_not_voice() -> None:
    assert not any(decisions(bytes(RATE * 2 * 2)))


def test_white_noise_is_not_voice() -> None:
    assert not any(decisions(white_noise()))


def test_engine_hum_never_adds_up_to_half_a_second_of_voice() -> None:
    assert sum(decisions(engine_hum())) * 0.02 < 0.5


def test_speech_is_voice() -> None:
    assert any(decisions(speech()))


def test_silero_v6_hears_voice_in_96_of_the_131_packets_of_the_recording() -> None:
    assert sum(decisions(speech())) == 96
