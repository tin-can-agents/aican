from aican_audio.domain.limiting import drained, limiting_filters, lookahead, owed_after
from hypothesis import given
from hypothesis import strategies as st

RATES = st.integers(min_value=1, max_value=384_000)
AMOUNTS = st.integers(min_value=-10_000, max_value=10_000)
SIZES = st.integers(min_value=1, max_value=10_000)


def rates_of(filters: tuple[tuple[str, str], ...]) -> tuple[str, ...]:
    return tuple(arguments for name, arguments in filters if name == "aresample")


@given(st.floats(min_value=-60.0, max_value=0.0), RATES)
def test_the_limiter_comes_back_to_the_rate_it_was_given(ceiling: float, rate: int) -> None:
    assert rates_of(limiting_filters(ceiling, rate))[-1] == str(rate)


@given(RATES)
def test_the_lookahead_never_exceeds_the_rate(rate: int) -> None:
    assert lookahead(rate) <= rate


@given(AMOUNTS, SIZES, AMOUNTS)
def test_a_sound_owes_the_delay_whatever_was_owed(owed: int, size: int, delayed: int) -> None:
    assert owed_after(heard=True, owed=owed, size=size, delayed=delayed) == delayed


@given(AMOUNTS, SIZES, AMOUNTS)
def test_without_a_sound_what_is_owed_only_falls(owed: int, size: int, delayed: int) -> None:
    assert owed_after(heard=False, owed=owed, size=size, delayed=delayed) < owed


@given(AMOUNTS)
def test_a_sound_is_never_drained(owed: int) -> None:
    assert not drained(heard=True, owed=owed)
