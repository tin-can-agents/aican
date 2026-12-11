from aican_voice_detector_silero.domain.windows import WINDOW, whole
from hypothesis import given
from hypothesis import strategies as st


@given(st.integers(min_value=0))
def test_the_samples_taken_fill_windows_and_fewer_than_one_window_is_left(samples: int) -> None:
    taken = whole(samples)
    assert (taken % WINDOW, 0 <= samples - taken < WINDOW) == (0, True)
