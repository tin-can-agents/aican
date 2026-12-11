import numpy as np
from aican_audio.filtering import filtering

RATE = 48000
SOUND = np.array([1000, -1000] * 1500, dtype=np.int16).tobytes()


def test_a_sound_goes_through_the_filters_in_their_order() -> None:
    filters = (("volume", "0.5"), ("volume", "eval=frame:volume=0.5"))
    halved = filtering(filters, rate=RATE, sample_format="s16")
    assert halved.push(SOUND) + halved.end() == np.array([250, -250] * 1500, dtype=np.int16).tobytes()


def test_a_sound_in_floats_comes_out_in_16_bits() -> None:
    same = filtering((), rate=RATE, sample_format="flt")
    floats = (np.frombuffer(SOUND, dtype=np.int16) / np.float32(32768)).tobytes()
    assert same.push(floats) + same.end() == SOUND


def test_what_a_filter_holds_back_comes_out_at_the_end() -> None:
    slower = filtering((("atempo", "0.5"),), rate=RATE, sample_format="s16")
    _ = slower.push(SOUND)
    assert slower.end() != b""
