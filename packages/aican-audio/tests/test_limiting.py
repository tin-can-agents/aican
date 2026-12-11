import math
from array import array

import numpy as np
import numpy.typing as npt
import pytest
import soxr
from aican_audio.limiting import Limiter, limiter

RATE = 48000
FRAME = 960
CEILING = -1.5
FULL = 32768.0

type Samples = npt.NDArray[np.float32]


def tone(peak: float, frequency: float = 440.0, seconds: float = 1.0, phase: float = 0.0) -> Samples:
    moments = np.arange(round(seconds * RATE)) / RATE
    return (peak * FULL * np.sin(2 * math.pi * frequency * moments + phase)).astype(np.float32)


def noise(level: float) -> Samples:
    voiceband = np.random.default_rng(253).normal(0.0, level, RATE // 2).astype(np.float32)
    return (soxr.resample(voiceband, RATE // 2, RATE) * FULL).astype(np.float32)


def opened(ceiling: float = CEILING) -> Limiter:
    return limiter(ceiling=ceiling, rate=RATE)


def limited(limiting: Limiter, summed: Samples, frame: int = FRAME) -> npt.NDArray[np.int16]:
    pieces = [
        limiting(summed[start : start + frame].tobytes(), frame * 2)
        for start in range(0, len(summed) // frame * frame, frame)
    ]
    return np.frombuffer(b"".join(pieces), dtype=np.int16)


def true_peak(samples: npt.NDArray[np.int16]) -> float:
    oversampled = soxr.resample(samples[RATE // 10 :].astype(np.float32) / np.float32(FULL), RATE, RATE * 8)
    inside = oversampled[RATE // 10 : -RATE // 10]
    return 20 * math.log10(max(abs(sample) for sample in array("f", inside.tobytes())))


def delay() -> int:
    impulse = np.zeros(RATE, dtype=np.float32)
    impulse[FRAME] = FULL / 2
    return int(np.abs(limited(opened(), impulse).astype(np.int32)).argmax()) - FRAME


@pytest.mark.parametrize(
    "loud",
    [tone(2.5), tone(1.0, frequency=12000.0, phase=math.pi / 4), tone(4.0, frequency=3000.0), noise(0.4)],
    ids=[
        "a sine above full scale",
        "a peak between two samples",
        "a high tone far above full scale",
        "a noise of the band of a voice",
    ],
)
def test_the_true_peak_of_a_loud_sound_stays_under_minus_one_decibel(loud: Samples) -> None:
    assert true_peak(limited(opened(), loud)) < -1.0


def test_a_lower_ceiling_lowers_the_peak() -> None:
    assert true_peak(limited(opened(-2.0), tone(2.5))) < true_peak(limited(opened(-1.0), tone(2.5))) - 0.9


def test_a_sound_under_the_ceiling_keeps_its_level() -> None:
    assert true_peak(limited(opened(), tone(0.5))) == pytest.approx(20 * math.log10(0.5), abs=0.05)


def test_what_is_limited_comes_out_under_six_milliseconds_later() -> None:
    assert 0 < delay() < 0.006 * RATE


@pytest.mark.parametrize("frame", [120, 480, 960, 2880])
def test_every_frame_comes_out_at_the_size_asked_whatever_the_size(frame: int) -> None:
    assert len(limited(opened(), tone(0.5), frame)) == RATE // frame * frame


def test_nothing_comes_out_while_nothing_was_played() -> None:
    assert opened()(b"", FRAME * 2) == b""


def test_the_end_of_a_sound_comes_out_in_the_frame_that_follows() -> None:
    limiting = opened()
    _ = limiting(tone(0.5)[:FRAME].tobytes(), FRAME * 2)
    assert np.frombuffer(limiting(b"", FRAME * 2), dtype=np.int16)[:240].any()


def test_nothing_comes_out_once_the_end_of_a_sound_is_out() -> None:
    limiting = opened()
    _ = limiting(tone(0.5)[:FRAME].tobytes(), FRAME * 2)
    _ = limiting(b"", FRAME * 2)
    assert limiting(b"", FRAME * 2) == b""


def test_frames_shorter_than_the_delay_let_the_whole_end_out() -> None:
    limiting = opened()
    _ = limiting(tone(0.5)[:120].tobytes(), 240)
    assert [len(limiting(b"", 240)) for _ in range(4)] == [240, 240, 240, 0]
