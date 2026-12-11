from aican_transport_pipewire.domain.position import LONGEST_GAP, WRAP, Position, moved
from hypothesis import given
from hypothesis import strategies as st

FRAMES = st.integers(min_value=0, max_value=WRAP - 1)
SAMPLES = st.integers(min_value=0)


@given(FRAMES, FRAMES, SAMPLES)
def test_the_position_never_goes_back(before: int, after: int, samples: int) -> None:
    position = Position(frame=before, period=256, samples=samples)
    assert moved(position, frame=after, period=256).samples >= samples


@given(FRAMES, st.integers(min_value=0, max_value=LONGEST_GAP), SAMPLES)
def test_the_position_advances_by_the_frames_passed(before: int, passed: int, samples: int) -> None:
    position = Position(frame=before, period=256, samples=samples)
    assert moved(position, frame=(before + passed) % WRAP, period=256).samples == samples + passed
