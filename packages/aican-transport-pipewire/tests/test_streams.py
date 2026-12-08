from array import array

from aican_transport.received import Frame, Overrun, Underrun
from aican_transport_pipewire.streams import MICROPHONE, Capture, Inbox, Playback, Position, to_floats, to_pcm

TEN_MS = bytes(960)


def floats(*values: float) -> bytes:
    return array("f", values).tobytes()


def frame(position: int, at: float = 0.0, pcm: bytes = TEN_MS) -> Frame:
    return Frame(pcm=pcm, at=at, position=position, speaker=MICROPHONE)


def captured(samples: int, position: int, at: float) -> tuple[bytes, int, float]:
    return bytes(samples * 2), position, at


def fed(*pieces: tuple[bytes, int, float]) -> list[Frame | None]:
    capture = Capture()
    return [capture.frame(pcm, position=position, at=at, rate=48_000) for pcm, position, at in pieces]


def test_floats_become_samples_clipped_to_their_range() -> None:
    assert to_pcm(floats(0.5, 2.0, -2.0)) == array("h", [16384, 32767, -32768]).tobytes()


def test_samples_become_floats() -> None:
    assert to_floats(array("h", [16384, -32768]).tobytes()) == floats(0.5, -1.0)


def test_what_is_put_is_taken_in_order_across_chunks() -> None:
    playback = Playback()
    playback.put(floats(0.1, 0.2))
    playback.put(floats(0.3, 0.4))
    assert [playback.take(3), playback.take(3)] == [floats(0.1, 0.2, 0.3), floats(0.4)]


def test_the_level_counts_the_samples_not_yet_taken() -> None:
    playback = Playback()
    playback.put(floats(0.1, 0.2, 0.3))
    _ = playback.take(1)
    assert playback.level == 2


def test_a_discard_drops_what_was_not_taken_and_keeps_what_comes_after() -> None:
    playback = Playback()
    playback.put(floats(0.1, 0.2))
    playback.put(floats(0.3))
    _ = playback.take(1)
    playback.discard()
    playback.put(floats(0.4))
    assert (playback.level, playback.take(4)) == (1, floats(0.4))


def test_periods_are_cut_into_whole_blocks_dated_from_their_first_sample() -> None:
    assert fed(captured(256, 0, 1.0), captured(256, 256, 2.0)) == [None, frame(0, at=2.0 - 256 / 48_000)]


def test_what_is_left_of_a_period_starts_the_next_frame() -> None:
    assert fed(captured(512, 0, 1.0), captured(448, 512, 2.0))[1] == frame(480, at=2.0 - 32 / 48_000)


def test_a_gap_drops_the_samples_held_and_shows_in_the_position() -> None:
    assert fed(captured(256, 0, 1.0), captured(480, 1024, 2.0))[1] == frame(1024, at=2.0)


def test_the_oldest_frame_is_dropped_when_the_bound_is_reached_and_an_overrun_counts_its_samples() -> None:
    inbox = Inbox(1)
    inbox.put(frame(0))
    inbox.put(frame(480))
    assert [inbox.take(), inbox.take(), inbox.take()] == [Overrun(dropped=480), frame(480), None]


def test_the_samples_missed_are_told_once() -> None:
    inbox = Inbox(1)
    inbox.miss(100)
    inbox.miss(28)
    assert [inbox.take(), inbox.take()] == [Underrun(missed=128), None]


def positions(*frames: int) -> list[int]:
    position = Position()
    return [position.of(frame, 256) for frame in frames]


def test_the_position_starts_at_zero_and_follows_the_frame_time_with_its_gaps() -> None:
    assert positions(1000, 1256, 2280) == [0, 256, 1280]


def test_the_position_follows_a_frame_time_that_wraps() -> None:
    assert positions(2**32 - 256, 0) == [0, 256]


def test_a_frame_time_that_changes_base_advances_the_position_by_one_period() -> None:
    assert positions(1_000_000, 10, 266) == [0, 256, 512]
