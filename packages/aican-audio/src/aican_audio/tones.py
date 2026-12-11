from typing import TYPE_CHECKING

import numpy as np

from aican_audio.pcm import Samples, from_float

if TYPE_CHECKING:
    from collections.abc import Sequence


def _tone(frequency: float, count: int, rate: int, peak: float) -> Samples:
    turns = np.arange(count, dtype=np.float32) * frequency / rate
    swell = np.hanning(count).astype(np.float32)
    return np.sin(2 * np.pi * turns).astype(np.float32) * swell * peak


def tones(frequencies: Sequence[float], *, rate: int, lasting: float, peak: float) -> bytes:
    count = round(rate * lasting)
    return b"".join(from_float(_tone(frequency, count, rate, peak)) for frequency in frequencies)
