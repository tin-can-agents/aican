from aican_turn_detector_smart_turn.domain.window import SIZE, missing


def test_the_window_holds_eight_seconds_at_16_khz() -> None:
    assert SIZE == 128000


def test_a_short_turn_misses_what_the_window_holds_beyond_it() -> None:
    assert missing(16000) == 112000


def test_a_turn_longer_than_the_window_misses_nothing() -> None:
    assert missing(SIZE + 1) == 0
