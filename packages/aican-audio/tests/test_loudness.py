import math

import numpy as np
import pytest
from aican_audio.loudness import loudness, loudness_of

RATE = 48000


def tone(peak: float, seconds: float = 2.0) -> bytes:
    moments = np.arange(round(RATE * seconds)) / RATE
    return (np.sin(2 * math.pi * 1000 * moments) * peak * 32767).astype(np.int16).tobytes()


def test_a_tone_at_minus_23_decibels_is_as_loud_as_the_standard_says() -> None:
    assert loudness_of(tone(10 ** (-20 / 20)), rate=RATE) == pytest.approx(-23.0, abs=0.2)


def test_a_sound_that_ends_inside_a_measure_has_its_loudness() -> None:
    assert loudness_of(tone(0.1, seconds=1.234), rate=RATE) == pytest.approx(-23.0, abs=0.2)


def test_a_silence_has_no_loudness() -> None:
    assert loudness_of(bytes(RATE * 2), rate=RATE) is None


def test_a_sound_shorter_than_a_block_of_the_standard_has_no_loudness() -> None:
    assert loudness_of(tone(0.5, seconds=0.2), rate=RATE) is None


def test_no_sound_has_no_loudness() -> None:
    assert loudness_of(b"", rate=RATE) is None


def test_a_sound_heard_in_pieces_is_as_loud_as_heard_whole() -> None:
    measured = loudness(rate=RATE)
    measured.hear(tone(0.5)[: RATE // 2])
    measured.hear(tone(0.5)[RATE // 2 :])
    assert measured.integrated == pytest.approx(loudness_of(tone(0.5), rate=RATE), abs=0.2)
