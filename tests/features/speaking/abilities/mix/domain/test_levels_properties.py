import pytest
from hypothesis import given
from hypothesis import strategies as st

from aican.features.speaking.abilities.mix.domain.levels import (
    AtLimit,
    Bound,
    Direction,
    Trim,
    amplified,
    bounded,
    stepped,
)

TRIMS = st.builds(
    Trim,
    step=st.floats(min_value=0.5, max_value=12.0),
    ceiling=st.floats(min_value=0.0, max_value=24.0),
    floor=st.floats(min_value=-48.0, max_value=0.0),
)
OFFSETS = st.floats(min_value=-60.0, max_value=60.0)
DIRECTIONS = st.sampled_from(Direction)


@given(TRIMS, OFFSETS, DIRECTIONS)
def test_a_step_never_leaves_the_bounds(trim: Trim, offset: float, direction: Direction) -> None:
    moved = stepped(bounded(offset, trim), direction, trim)
    assert isinstance(moved, AtLimit) or trim.floor <= moved <= trim.ceiling


@given(TRIMS, OFFSETS)
def test_a_step_louder_never_lowers_the_voice(trim: Trim, offset: float) -> None:
    start = bounded(offset, trim)
    moved = stepped(start, Direction.LOUDER, trim)
    assert isinstance(moved, AtLimit) or moved > start


@given(TRIMS, OFFSETS)
def test_a_step_softer_never_raises_the_voice(trim: Trim, offset: float) -> None:
    start = bounded(offset, trim)
    moved = stepped(start, Direction.SOFTER, trim)
    assert isinstance(moved, AtLimit) or moved < start


@given(TRIMS, OFFSETS)
def test_a_step_louder_is_refused_only_at_the_ceiling(trim: Trim, offset: float) -> None:
    start = bounded(offset, trim)
    assert stepped(start, Direction.LOUDER, trim) == AtLimit(bound=Bound.CEILING, offset=start) or start < trim.ceiling


@given(TRIMS, OFFSETS)
def test_a_step_softer_is_refused_only_at_the_floor(trim: Trim, offset: float) -> None:
    start = bounded(offset, trim)
    assert stepped(start, Direction.SOFTER, trim) == AtLimit(bound=Bound.FLOOR, offset=start) or start > trim.floor


@given(TRIMS, OFFSETS)
def test_a_bounded_offset_stays_put_once_bounded(trim: Trim, offset: float) -> None:
    assert bounded(bounded(offset, trim), trim) == bounded(offset, trim)


@given(st.floats(min_value=0.01, max_value=8.0), st.floats(min_value=-24.0, max_value=24.0))
def test_a_step_back_restores_the_gain(gain: float, offset: float) -> None:
    assert amplified(amplified(gain, offset), -offset) == pytest.approx(gain)
