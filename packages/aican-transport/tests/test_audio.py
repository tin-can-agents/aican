from aican_transport.audio import BLOCK, BLOCK_BYTES, CHANNELS, RATE, WIDTH


def test_the_port_carries_pcm_s16_mono_at_48_khz() -> None:
    assert (RATE, WIDTH, CHANNELS) == (48_000, 2, 1)


def test_a_block_lasts_ten_milliseconds() -> None:
    assert (BLOCK / RATE, BLOCK_BYTES) == (0.01, 960)
