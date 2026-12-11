from functools import reduce

from aican_transport.received import Frame, Received, Speaker, SpeakerJoined
from aican_transport_mumble.domain.waiting import NOTHING_WAITING, Waiting, put
from hypothesis import given
from hypothesis import strategies as st

SOMEONE = Speaker(id="someone", name="Someone")
ITEMS = st.lists(
    st.builds(Frame, pcm=st.just(bytes(960)), at=st.just(0.0), position=st.integers(), speaker=st.just(SOMEONE))
    | st.just(SpeakerJoined(speaker=SOMEONE))
)
BOUNDS = st.integers(min_value=1, max_value=4)


def holding(bound: int, items: list[Received]) -> Waiting:
    return reduce(lambda waiting, item: put(waiting, item, bound), items, NOTHING_WAITING)


def frames(items: tuple[Received, ...] | list[Received]) -> list[Frame]:
    return [each for each in items if isinstance(each, Frame)]


@given(ITEMS, BOUNDS)
def test_no_more_frames_wait_than_the_bound(items: list[Received], bound: int) -> None:
    assert len(frames(holding(bound, items).items)) <= bound


@given(ITEMS, BOUNDS)
def test_the_frames_waiting_are_the_latest_ones(items: list[Received], bound: int) -> None:
    assert frames(holding(bound, items).items) == frames(items)[-bound:]


@given(ITEMS, BOUNDS)
def test_every_frame_waits_or_is_counted_among_the_dropped(items: list[Received], bound: int) -> None:
    waiting = holding(bound, items)
    assert waiting.dropped // 480 + len(frames(waiting.items)) == len(frames(items))
