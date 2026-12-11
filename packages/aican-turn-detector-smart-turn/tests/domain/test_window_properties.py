from aican_turn_detector_smart_turn.domain.window import SIZE, missing
from hypothesis import given
from hypothesis import strategies as st


@given(st.integers(min_value=0))
def test_a_turn_with_what_it_misses_fills_the_window(samples: int) -> None:
    assert min(samples, SIZE) + missing(samples) == SIZE
