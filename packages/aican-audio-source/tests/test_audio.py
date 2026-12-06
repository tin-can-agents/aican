from aican_audio_source.audio import CHANNELS, RATE, WIDTH


def test_the_audio_is_48_khz_mono_s16() -> None:
    assert (RATE, WIDTH, CHANNELS) == (48_000, 2, 1)
