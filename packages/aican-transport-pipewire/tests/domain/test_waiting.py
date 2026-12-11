from functools import reduce

from aican_transport.received import Frame, Overrun, Underrun
from aican_transport_pipewire.domain.capture import MICROPHONE
from aican_transport_pipewire.domain.waiting import NOTHING_WAITING, Waiting, missing, put, taken


def frame(position: int, size: int = 960) -> Frame:
    return Frame(pcm=bytes(size), at=0.0, position=position, speaker=MICROPHONE)


def holding(bound: int, *frames: Frame) -> Waiting:
    return reduce(lambda waiting, each: put(waiting, each, bound), frames, NOTHING_WAITING)


def test_nothing_is_taken_from_nothing() -> None:
    assert taken(NOTHING_WAITING) == (None, NOTHING_WAITING)


def test_the_first_frame_put_is_the_first_taken() -> None:
    assert taken(holding(2, frame(0), frame(480))) == (
        frame(0),
        Waiting(frames=(frame(480),), dropped=0, missed=0),
    )


def test_the_oldest_frame_is_dropped_when_the_bound_is_reached() -> None:
    assert holding(1, frame(0), frame(480)) == Waiting(frames=(frame(480),), dropped=480, missed=0)


def test_the_samples_dropped_add_up() -> None:
    assert holding(1, frame(0), frame(480), frame(960)).dropped == 960


def test_half_a_sample_dropped_is_not_counted() -> None:
    assert holding(1, frame(0, size=3), frame(480)).dropped == 1


def test_the_samples_missed_add_up() -> None:
    assert missing(missing(holding(1, frame(0), frame(480)), 100), 28) == Waiting(
        frames=(frame(480),), dropped=480, missed=128
    )


def test_a_frame_put_keeps_the_samples_missed() -> None:
    assert put(missing(NOTHING_WAITING, 100), frame(0), 1).missed == 100


def test_an_overrun_is_told_before_what_was_missed() -> None:
    assert taken(Waiting(frames=(frame(0),), dropped=480, missed=100)) == (
        Overrun(dropped=480),
        Waiting(frames=(frame(0),), dropped=0, missed=100),
    )


def test_what_was_missed_is_told_before_the_frames() -> None:
    assert taken(Waiting(frames=(frame(0),), dropped=0, missed=100)) == (
        Underrun(missed=100),
        Waiting(frames=(frame(0),), dropped=0, missed=0),
    )
