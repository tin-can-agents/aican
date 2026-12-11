from itertools import accumulate

from aican_transport.audio import RATE
from aican_transport_pipewire.domain.position import START, Position, moved


def positions(*frames: int) -> list[int]:
    followed = accumulate(frames, lambda position, frame: moved(position, frame=frame, period=256), initial=START)
    return [position.samples for position in followed][1:]


def test_the_position_starts_at_zero_and_follows_the_frame_time_with_its_gaps() -> None:
    assert positions(1000, 1256, 2280) == [0, 256, 1280]


def test_the_position_follows_a_frame_time_that_wraps() -> None:
    assert positions(2**32 - 256, 0) == [0, 256]


def test_a_frame_time_that_changes_base_advances_the_position_by_one_period() -> None:
    assert positions(1_000_000, 10, 266) == [0, 256, 512]


def test_a_gap_as_long_as_the_longest_is_still_followed() -> None:
    assert positions(0, RATE * 60) == [0, RATE * 60]


def test_a_gap_longer_than_the_longest_counts_one_period() -> None:
    assert positions(0, RATE * 60 + 1) == [0, 256]


def test_nothing_has_passed_at_the_start() -> None:
    assert Position(frame=None, period=0, samples=0) == START
