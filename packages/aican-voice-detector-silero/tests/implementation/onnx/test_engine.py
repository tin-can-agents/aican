from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt
from aican_voice_detector_silero.implementation.onnx.engine import SileroDetector

RATE = 16000
WINDOW_BYTES = 512 * 2


@dataclass(frozen=True, slots=True)
class CountingSession:
    inputs: list[npt.NDArray[np.float32] | npt.NDArray[np.int64]] = field(default_factory=list)

    def run(
        self, output_names: None, input_feed: Mapping[str, npt.NDArray[np.float32] | npt.NDArray[np.int64]]
    ) -> Sequence[npt.NDArray[np.float32]]:
        _ = output_names
        self.inputs.append(input_feed["input"])
        return [np.array([len(self.inputs) / 10]), np.zeros((2, 1, 128), dtype=np.float32)]


def scored(*packets: bytes) -> list[float]:
    detector = SileroDetector(session=CountingSession(), voice_probability=0.5)
    return [round(detector.probability(packet, RATE), 3) for packet in packets]


def test_a_packet_shorter_than_a_window_keeps_the_last_probability() -> None:
    assert scored(bytes(WINDOW_BYTES), bytes(WINDOW_BYTES // 2)) == [0.1, 0.1]


def test_packets_add_up_to_a_window() -> None:
    assert scored(bytes(WINDOW_BYTES // 2), bytes(WINDOW_BYTES // 2)) == [0.0, 0.1]


def test_a_packet_of_two_windows_has_the_probability_of_the_last() -> None:
    assert scored(bytes(WINDOW_BYTES * 2)) == [0.2]


def test_a_sound_counts_as_voice_from_the_probability_of_the_settings() -> None:
    assert SileroDetector(session=CountingSession(), voice_probability=0.7).threshold == 0.7
