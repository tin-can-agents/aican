from functools import reduce

from aican_transport.received import Frame, Overrun, Received, Speaker, SpeakerJoined
from aican_transport_mumble.domain.waiting import NOTHING_WAITING, Waiting, put, taken

SOMEONE = Speaker(id="someone", name="Someone")
JOINED = SpeakerJoined(speaker=SOMEONE)


def frame(position: int) -> Frame:
    return Frame(pcm=bytes(960), at=0.0, position=position, speaker=SOMEONE)


def holding(bound: int, *items: Received) -> Waiting:
    return reduce(lambda waiting, item: put(waiting, item, bound), items, NOTHING_WAITING)


def test_nothing_is_taken_from_nothing() -> None:
    assert taken(NOTHING_WAITING) is None


def test_the_first_put_is_the_first_taken() -> None:
    assert taken(holding(3, frame(0), JOINED)) == (frame(0), Waiting(items=(JOINED,), dropped=0))


def test_frames_up_to_the_bound_are_all_kept() -> None:
    assert holding(2, frame(0), frame(480)) == Waiting(items=(frame(0), frame(480)), dropped=0)


def test_the_oldest_frame_makes_room_for_one_beyond_the_bound() -> None:
    assert holding(1, JOINED, frame(0), frame(480)) == Waiting(items=(JOINED, frame(480)), dropped=480)


def test_the_samples_dropped_add_up() -> None:
    assert holding(1, frame(0), frame(480), JOINED, frame(960)).dropped == 960


def test_a_fact_never_drops_a_frame() -> None:
    assert holding(1, frame(0), JOINED).items == (frame(0), JOINED)


def test_what_comes_after_the_frame_dropped_keeps_its_order() -> None:
    assert holding(2, frame(0), JOINED, frame(480), frame(960)).items == (JOINED, frame(480), frame(960))


def test_an_overrun_is_told_before_what_waits() -> None:
    assert taken(Waiting(items=(frame(480),), dropped=480)) == (
        Overrun(dropped=480),
        Waiting(items=(frame(480),), dropped=0),
    )


def test_half_a_sample_dropped_is_not_counted() -> None:
    cut = Frame(pcm=bytes(3), at=0.0, position=0, speaker=SOMEONE)
    assert holding(1, cut, frame(480)).dropped == 1
