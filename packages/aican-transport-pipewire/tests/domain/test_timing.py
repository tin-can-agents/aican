from aican_transport_pipewire.domain.timing import samples_wanted, started


def test_a_cycle_started_as_long_ago_as_the_frames_passed_since() -> None:
    assert started(10.0, frame_time=48_000, frame=24_000) == 9.5


def test_a_frame_time_that_wrapped_is_followed() -> None:
    assert started(10.0, frame_time=0, frame=2**32 - 24_000) == 9.5


def test_the_sound_ahead_is_one_period_and_the_buffer_in_whole_blocks() -> None:
    assert samples_wanted(period=256, buffer=20, level=0) == 1440


def test_a_whole_number_of_blocks_is_not_rounded_up() -> None:
    assert samples_wanted(period=480, buffer=0, level=0) == 480


def test_one_sample_short_pulls_a_whole_block() -> None:
    assert samples_wanted(period=256, buffer=20, level=1215) == 480


def test_enough_sound_ahead_pulls_nothing() -> None:
    assert samples_wanted(period=256, buffer=20, level=1216) == 0


def test_too_much_sound_ahead_pulls_nothing() -> None:
    assert samples_wanted(period=256, buffer=20, level=9600) == 0
