import wave
from pathlib import Path

import numpy as np
from aican_audio.pcm import from_float
from aican_voice_detector_silero.engine import SileroDetector, load_silero
from aican_voice_detector_silero.settings import SileroSettings

RATE = 48000
PACKET_BYTES = 960 * 2
THRESHOLD = 0.5
FIXTURES = Path(__file__).parents[3] / "tests" / "fixtures"


def speech() -> bytes:
    with wave.open(str(FIXTURES / "speech.wav"), "rb") as recording:
        return recording.readframes(recording.getnframes())


def packets(pcm: bytes) -> list[bytes]:
    return [pcm[start : start + PACKET_BYTES] for start in range(0, len(pcm) - PACKET_BYTES + 1, PACKET_BYTES)]


def silero_model() -> SileroSettings:
    return SileroSettings()


def probabilities(pcm: bytes) -> list[float]:
    detector = SileroDetector(session=load_silero(str(silero_model().url), silero_model().hash), threshold=THRESHOLD)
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
