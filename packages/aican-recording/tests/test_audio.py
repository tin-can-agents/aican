from aican_recording.audio import CHANNELS, RATE, WIDTH


def test_a_take_is_signed_16_bit_mono_at_48_khz() -> None:
    assert (RATE, WIDTH, CHANNELS) == (48_000, 2, 1)
