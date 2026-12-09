import pytest

from aican.features.speaking.abilities.mix.domain.levels import (
    FIXED,
    AtLimit,
    Bound,
    Direction,
    Trim,
    amplified,
    bounded,
    stepped,
)

VOICE = Trim(step=3.0, ceiling=6.0, floor=-12.0)


def test_a_step_louder_adds_the_step() -> None:
    assert stepped(0.0, Direction.LOUDER, VOICE) == 3.0


def test_a_step_softer_takes_the_step_away() -> None:
    assert stepped(0.0, Direction.SOFTER, VOICE) == -3.0


def test_a_step_louder_stops_at_the_ceiling() -> None:
    assert stepped(4.0, Direction.LOUDER, VOICE) == 6.0


def test_a_step_softer_stops_at_the_floor() -> None:
    assert stepped(-10.0, Direction.SOFTER, VOICE) == -12.0


def test_a_step_louder_at_the_ceiling_is_refused_at_the_ceiling() -> None:
    assert stepped(6.0, Direction.LOUDER, VOICE) == AtLimit(bound=Bound.CEILING, offset=6.0)


def test_a_step_softer_at_the_floor_is_refused_at_the_floor() -> None:
    assert stepped(-12.0, Direction.SOFTER, VOICE) == AtLimit(bound=Bound.FLOOR, offset=-12.0)


def test_a_fixed_channel_refuses_every_step() -> None:
    assert stepped(0.0, Direction.LOUDER, FIXED) == AtLimit(bound=Bound.CEILING, offset=0.0)


def test_an_offset_above_the_ceiling_is_held_at_it() -> None:
    assert bounded(9.0, VOICE) == 6.0


def test_an_offset_below_the_floor_is_held_at_it() -> None:
    assert bounded(-15.0, VOICE) == -12.0


def test_an_offset_within_the_bounds_is_kept() -> None:
    assert bounded(-3.0, VOICE) == -3.0


def test_no_offset_keeps_the_gain() -> None:
    assert amplified(0.5, 0.0) == 0.5


def test_twenty_decibels_multiply_the_gain_by_ten() -> None:
    assert amplified(0.5, 20.0) == pytest.approx(5.0)


def test_six_decibels_about_double_the_gain() -> None:
    assert amplified(1.0, 6.0) == pytest.approx(1.995, abs=1e-3)


def test_a_channel_its_settings_do_not_move_has_no_step_and_no_room() -> None:
    assert Trim(step=0.0, ceiling=0.0, floor=0.0) == FIXED
