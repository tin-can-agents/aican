from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np
import numpy.typing as npt
from aican_testing.samples import speech
from aican_turn_detector_smart_turn.implementation.onnx.engine import completion, features

RATE = 48000
REFERENCE_FEATURES = Path(__file__).parents[2] / "fixtures" / "speech_smart_turn_features.npy"


def reference_features() -> np.ndarray:
    with REFERENCE_FEATURES.open("rb") as reference:
        return np.lib.format.read_array(reference)


def test_the_features_cover_eight_seconds_of_whisper_frames() -> None:
    assert features(speech(), RATE).shape == (1, 80, 800)


def test_a_turn_longer_than_eight_seconds_keeps_its_end() -> None:
    long_turn = bytes(RATE * 2 * 10) + speech()
    assert np.allclose(features(long_turn, RATE), features(bytes(RATE * 2 * 6) + speech(), RATE), atol=1e-4)


def test_a_short_turn_is_padded_before_its_start() -> None:
    assert np.allclose(features(speech(), RATE), features(bytes(RATE * 2) + speech(), RATE), atol=1e-2)


class ThreeQuartersSure:
    def run(
        self, output_names: None, input_feed: Mapping[str, npt.NDArray[np.float32]]
    ) -> Sequence[npt.NDArray[np.float32]]:
        certainty = 0.75 if output_names is None else 0.0
        return [np.full((len(input_feed["input_features"]), 1), certainty, dtype=np.float32)]


def test_the_completion_is_the_probability_the_model_gives() -> None:
    assert completion(ThreeQuartersSure(), speech(), RATE) == 0.75


def test_the_features_of_the_recording_match_the_reference() -> None:
    assert np.allclose(features(speech(), RATE), reference_features(), atol=1e-4)
