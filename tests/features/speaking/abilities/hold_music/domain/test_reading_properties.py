from hypothesis import given
from hypothesis import strategies as st

from aican.features.speaking.abilities.hold_music.domain.reading import (
    Mode,
    Queue,
    Reading,
    nothing_queued,
    passing,
    taken,
)

tracks = st.lists(st.text(), min_size=2, unique=True).map(tuple)
modes = st.sampled_from(Mode)


def reading(mode: Mode) -> Reading:
    return Reading(mode=mode, repeat=True)


def whole_pass(queue: Queue[str], mode: Mode, whole: tuple[str, ...], drawn: tuple[str, ...]) -> Queue[str]:
    return passing(queue, reading(mode), whole, lambda _whole: drawn, str)


def played(queue: Queue[str]) -> Queue[str]:
    return played(taken(queue)) if queue.ahead else queue


@given(tracks.flatmap(lambda each: st.tuples(st.just(each), st.permutations(each).map(tuple))), modes)
def test_a_pass_plays_every_track_once(each: tuple[tuple[str, ...], tuple[str, ...]], mode: Mode) -> None:
    whole, drawn = each
    assert sorted(whole_pass(nothing_queued(), mode, whole, drawn).ahead) == sorted(whole)


@given(tracks.flatmap(lambda each: st.tuples(st.permutations(each).map(tuple), st.permutations(each).map(tuple))))
def test_a_shuffled_pass_never_starts_with_the_track_that_just_played(
    each: tuple[tuple[str, ...], tuple[str, ...]],
) -> None:
    first, second = each
    before = played(whole_pass(nothing_queued(), Mode.SHUFFLED, first, first))
    assert whole_pass(before, Mode.SHUFFLED, first, second).ahead[0] != before.last
