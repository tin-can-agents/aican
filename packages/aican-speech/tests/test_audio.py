from aican_speech.audio import RATE, WIDTH


def test_the_voice_is_canonical_pcm_at_48_khz_in_16_bits() -> None:
    assert (RATE, WIDTH) == (48_000, 2)
