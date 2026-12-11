from aican_turn_detector_smart_turn.domain.judgement import outlasts
from hypothesis import given
from hypothesis import strategies as st

durations = st.floats(min_value=0.0, max_value=60.0)


@given(durations, durations)
def test_of_two_silences_at_most_one_outlasts_the_other(one: float, other: float) -> None:
    assert not (outlasts(one, other) and outlasts(other, one))
