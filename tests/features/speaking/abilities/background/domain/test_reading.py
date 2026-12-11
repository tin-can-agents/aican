import pytest

from aican.features.speaking.abilities.background.domain.reading import (
    Mode,
    Queue,
    Reading,
    alone,
    nothing_queued,
    over,
    passing,
    put_back,
    reordered,
    taken,
)

SHUFFLED = Reading(mode=Mode.SHUFFLED, repeat=True)
IN_ORDER = Reading(mode=Mode.IN_ORDER, repeat=True)
ONCE = Reading(mode=Mode.IN_ORDER, repeat=False)


def rotated(tracks: tuple[str, ...]) -> tuple[str, ...]:
    return (*tracks[1:], *tracks[:1])


def queue(*ahead: str, last: str | None = None, whole: tuple[str, ...] = ("a", "b", "c")) -> Queue[str]:
    return Queue(whole=whole, ahead=ahead, last=last)


def passed(last: str | None, reading: Reading, *whole: str) -> Queue[str]:
    return passing(queue(last=last), reading, whole, rotated, str.lower)


def test_nothing_queued_is_not_over() -> None:
    nothing: Queue[str] = nothing_queued()
    assert not over(nothing, ONCE)


def test_nothing_queued_holds_no_track() -> None:
    nothing: Queue[str] = nothing_queued()
    assert nothing == Queue(whole=(), ahead=(), last=None)


def test_a_pass_read_once_is_over_after_its_last_track() -> None:
    assert over(queue(last="c"), ONCE)


def test_a_pass_with_a_track_ahead_is_not_over() -> None:
    assert not over(queue("c"), ONCE)


def test_a_pass_that_repeats_is_never_over() -> None:
    assert not over(queue(last="c"), IN_ORDER)


def test_a_pass_in_order_keeps_the_order_of_the_source() -> None:
    assert passed(None, IN_ORDER, "a", "b", "c") == queue("a", "b", "c")


def test_a_shuffled_pass_takes_the_order_drawn() -> None:
    assert passed(None, SHUFFLED, "a", "b", "c") == queue("b", "c", "a")


def test_a_shuffled_pass_never_starts_with_the_last_track_of_the_one_before() -> None:
    assert passed("B", SHUFFLED, "a", "b", "c").ahead == ("c", "a", "b")


def test_a_pass_in_order_may_start_with_the_last_track_of_the_one_before() -> None:
    assert passed("a", IN_ORDER, "a", "b").ahead == ("a", "b")


@pytest.mark.parametrize("last", [None, "a"])
def test_a_single_track_plays_again(last: str | None) -> None:
    assert passed(last, SHUFFLED, "a").ahead == ("a",)


def test_a_pass_of_nothing_is_empty() -> None:
    assert passed("a", SHUFFLED).ahead == ()


def test_the_track_taken_is_the_last_one() -> None:
    assert taken(queue("a", "b")) == queue("b", last="a")


def test_a_queue_put_in_order_goes_on_after_the_track_taken_last() -> None:
    assert reordered(queue("a", last="B"), Mode.IN_ORDER, rotated, str.lower) == queue("c", last="B")


def test_a_queue_put_in_order_before_any_track_is_whole() -> None:
    assert reordered(queue("c", "a", "b"), Mode.IN_ORDER, rotated, str.lower) == queue("a", "b", "c")


def test_a_queue_put_in_order_after_a_track_that_left_has_nothing_ahead() -> None:
    assert reordered(queue("a", last="z"), Mode.IN_ORDER, rotated, str.lower) == queue(last="z")


def test_a_queue_shuffled_draws_what_is_ahead() -> None:
    assert reordered(queue("b", "c", last="a"), Mode.SHUFFLED, rotated, str.lower) == queue("c", "b", last="a")


def test_a_pass_of_one_track_holds_it_alone() -> None:
    assert alone(queue(whole=("a",)))


@pytest.mark.parametrize("whole", [(), ("a", "b")])
def test_a_pass_of_no_track_or_of_several_holds_none_alone(whole: tuple[str, ...]) -> None:
    assert not alone(queue(whole=whole))


def test_a_track_put_back_is_the_next_one() -> None:
    assert put_back(queue("b", last="a")) == queue("a", "b", last="a")


def test_before_any_track_nothing_is_put_back() -> None:
    assert put_back(queue("b")) == queue("b")
