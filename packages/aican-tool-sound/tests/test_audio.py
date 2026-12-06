from aican_tool_sound.audio import CHANNELS, RATE, WIDTH


def test_the_sound_is_mono_samples_of_16_bits_at_48_khz() -> None:
    assert (RATE, WIDTH, CHANNELS) == (48_000, 2, 1)
