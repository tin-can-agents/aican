from dataclasses import dataclass

from aican_completion.domain.walk import Entry, Walk, over, question, started, taken
from hypothesis import given
from hypothesis import strategies as st


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    word: str
    description: str


WORDS = st.lists(st.text(min_size=1), min_size=1, max_size=4).map(tuple)
ENTRIES = st.builds(Entry, words=WORDS, description=st.text())
CANDIDATES = st.lists(st.builds(Candidate, word=st.text(min_size=1), description=st.text()))
PENDING = st.lists(ENTRIES, min_size=1).map(tuple)
WALKS = st.builds(Walk, pending=PENDING, entries=st.lists(ENTRIES).map(tuple))


def known(walk: Walk) -> int:
    return len(walk.pending) + len(walk.entries)


@given(CANDIDATES)
def test_a_walk_starts_with_one_command_per_candidate(candidates: list[Candidate]) -> None:
    assert known(started(candidates)) == len(candidates)


@given(WALKS, CANDIDATES)
def test_a_step_keeps_one_more_command_and_adds_the_subcommands_it_found(walk: Walk, below: list[Candidate]) -> None:
    assert known(taken(walk, below)) == known(walk) + len(below)


@given(WALKS, CANDIDATES)
def test_a_step_keeps_the_next_command(walk: Walk, below: list[Candidate]) -> None:
    assert taken(walk, below).entries[-1] == walk.pending[0]


def length_of_next(walk: Walk) -> int:
    return len(walk.pending[0].words)


@given(WALKS, st.integers(min_value=1, max_value=5))
def test_a_command_above_the_depth_is_asked_by_its_own_words(walk: Walk, beyond: int) -> None:
    assert question(walk, length_of_next(walk) + beyond) == walk.pending[0].words


@given(WALKS, st.integers(min_value=0, max_value=5))
def test_a_command_at_or_below_the_depth_is_not_asked(walk: Walk, under: int) -> None:
    assert question(walk, length_of_next(walk) - under) is None


@given(st.lists(ENTRIES).map(tuple), st.integers(min_value=0, max_value=10))
def test_a_walk_with_nothing_to_visit_is_always_over(entries: tuple[Entry, ...], largest: int) -> None:
    assert over(Walk(pending=(), entries=entries), largest)
