import pytest
from aican_effect_ffmpeg.domain.chain import NATURAL, Compression, Speed, filters_of, linear
from hypothesis import given
from hypothesis import strategies as st

LEVELS = st.floats(min_value=-60.0, max_value=60.0)
SPEEDS = st.builds(Speed, factor=st.floats(min_value=0.5, max_value=2.0))
COMPRESSIONS = st.builds(Compression, threshold=LEVELS, ratio=LEVELS, attack=LEVELS, release=LEVELS, makeup=LEVELS)
CHAINS = st.lists(st.one_of(SPEEDS, COMPRESSIONS))


@given(LEVELS, LEVELS)
def test_decibels_added_multiply_their_factors(first: float, second: float) -> None:
    assert linear(first + second) == pytest.approx(linear(first) * linear(second))


@given(SPEEDS)
def test_only_a_speed_other_than_the_natural_one_adds_a_filter(speed: Speed) -> None:
    assert len(speed.filters) == (0 if speed.factor == NATURAL else 1)


@given(CHAINS, CHAINS)
def test_a_chain_followed_by_another_is_their_filters_one_after_the_other(
    first: list[Speed | Compression], second: list[Speed | Compression]
) -> None:
    assert filters_of([*first, *second]) == filters_of(first) + filters_of(second)
