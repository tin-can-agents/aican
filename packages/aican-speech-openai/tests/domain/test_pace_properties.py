from aican_speech_openai.domain.pace import NATURAL_PACE, tempo
from hypothesis import given
from hypothesis import strategies as st


@given(st.floats(min_value=0.5, max_value=2.0))
def test_only_a_pace_other_than_the_natural_one_adds_a_filter(factor: float) -> None:
    assert len(tempo(factor)) == (0 if factor == NATURAL_PACE else 1)
