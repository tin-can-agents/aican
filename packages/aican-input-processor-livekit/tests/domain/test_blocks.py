from aican_input_processor_livekit.domain.blocks import block_samples, blocks, filled, milliseconds


def test_a_block_lasts_ten_milliseconds() -> None:
    assert block_samples(48000) == 480


def test_a_block_of_a_rate_that_ten_milliseconds_do_not_divide_is_rounded() -> None:
    assert block_samples(22050) == 220


def test_what_is_heard_goes_block_by_block_with_what_was_played() -> None:
    assert blocks(b"abcd", b"wxyz", 2) == [(b"ab", b"wx"), (b"cd", b"yz")]


def test_the_last_block_may_be_shorter() -> None:
    assert blocks(b"abc", b"xyz", 2) == [(b"ab", b"xy"), (b"c", b"z")]


def test_a_block_too_short_is_filled_with_silence() -> None:
    assert filled(b"ab", 4) == b"ab\x00\x00"


def test_a_delay_is_told_in_whole_milliseconds() -> None:
    assert milliseconds(0.2304) == 230
