from aican_transport_mumble.domain.stalls import STALL_THRESHOLD, Following, Heard, followed, skipped
from hypothesis import given
from hypothesis import strategies as st

HEARD = st.builds(
    Heard,
    samples=st.sampled_from([480, 960, 1920]),
    at=st.floats(min_value=0.0, max_value=1e6),
    frame_number=st.integers(min_value=0, max_value=10_000),
    last=st.booleans(),
)
FOLLOWING = st.builds(Following, previous=st.none() | HEARD, recovery=st.none())
COUNTED = st.integers(min_value=0)


@given(FOLLOWING, HEARD, COUNTED)
def test_a_frame_never_stands_before_the_samples_counted(following: Following, heard: Heard, counted: int) -> None:
    assert followed(following, heard, counted).position >= counted


@given(FOLLOWING, HEARD, COUNTED)
def test_a_recovery_follows_a_stall_and_nothing_else(following: Following, heard: Heard, counted: int) -> None:
    step = followed(following, heard, counted)
    assert (step.stalled is None) == (step.following.recovery is None)


@given(FOLLOWING, HEARD, COUNTED)
def test_a_stall_waited_at_least_its_threshold(following: Following, heard: Heard, counted: int) -> None:
    stalled = followed(following, heard, counted).stalled
    assert stalled is None or stalled.waited >= STALL_THRESHOLD


@given(st.none() | HEARD, HEARD)
def test_no_frame_is_skipped_backwards(previous: Heard | None, heard: Heard) -> None:
    assert skipped(previous, heard) >= 0
