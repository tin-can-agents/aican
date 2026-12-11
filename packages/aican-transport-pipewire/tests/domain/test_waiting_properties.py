from functools import reduce

from aican_transport.received import Frame
from aican_transport_pipewire.domain.capture import MICROPHONE
from aican_transport_pipewire.domain.waiting import NOTHING_WAITING, Waiting, put
from hypothesis import given
from hypothesis import strategies as st

FRAMES = st.lists(
    st.builds(Frame, pcm=st.just(bytes(960)), at=st.just(0.0), position=st.integers(), speaker=st.just(MICROPHONE))
)
BOUNDS = st.integers(min_value=1, max_value=4)


def holding(bound: int, frames: list[Frame]) -> Waiting:
    return reduce(lambda waiting, each: put(waiting, each, bound), frames, NOTHING_WAITING)


@given(FRAMES, BOUNDS)
def test_the_frames_waiting_are_the_latest_ones(frames: list[Frame], bound: int) -> None:
    assert holding(bound, frames).frames == tuple(frames[-bound:])


@given(FRAMES, BOUNDS)
def test_every_frame_waits_or_is_counted_among_the_dropped(frames: list[Frame], bound: int) -> None:
    waiting = holding(bound, frames)
    assert waiting.dropped // 480 + len(waiting.frames) == len(frames)
