from typing import Final

import numpy as np
import pytest
from aican_audio.pcm import duration, to_float
from aican_audio.tones import tones

RATE: Final = 8_000


def loudest_frequency(pcm: bytes) -> float:
    spectrum = np.abs(np.fft.rfft(to_float(pcm)))
    return float(np.argmax(spectrum) * RATE / (len(pcm) / 2))


def test_each_tone_lasts_what_is_asked() -> None:
    assert duration(tones((440.0, 880.0), rate=RATE, lasting=0.5, peak=0.5), RATE) == 1.0


@pytest.mark.parametrize("frequency", [440.0, 880.0])
def test_a_tone_sounds_at_its_frequency(frequency: float) -> None:
    assert loudest_frequency(tones((frequency,), rate=RATE, lasting=1.0, peak=0.5)) == pytest.approx(frequency)


def test_the_tones_follow_in_their_order() -> None:
    low, high = (tones((frequency,), rate=RATE, lasting=0.2, peak=0.5) for frequency in (440.0, 880.0))
    assert tones((440.0, 880.0), rate=RATE, lasting=0.2, peak=0.5) == low + high


def test_a_tone_never_passes_its_peak() -> None:
    assert np.abs(to_float(tones((440.0,), rate=RATE, lasting=1.0, peak=0.25))).max() == pytest.approx(0.25, abs=0.01)


def test_a_tone_starts_and_ends_in_silence() -> None:
    sound = to_float(tones((440.0,), rate=RATE, lasting=0.2, peak=0.5))
    assert sound[[0, -1]].tolist() == [0.0, 0.0]
