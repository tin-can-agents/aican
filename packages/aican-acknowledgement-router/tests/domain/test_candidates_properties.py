from aican_acknowledgement_router.domain.candidates import candidates
from hypothesis import given
from hypothesis import strategies as st

SENTENCES = st.sampled_from(["One.", "Two.", "Three."])
POOLS = st.lists(SENTENCES, unique=True)


@given(POOLS, st.none() | SENTENCES)
def test_every_candidate_is_a_sentence_of_the_pool(pool: list[str], last: str | None) -> None:
    assert set(candidates({"question": pool}, "question", last)) <= set(pool)


@given(POOLS, st.none() | SENTENCES)
def test_a_pool_with_a_sentence_always_has_a_candidate(pool: list[str], last: str | None) -> None:
    assert bool(candidates({"question": pool}, "question", last)) == bool(pool)


@given(st.lists(SENTENCES, unique=True, min_size=2), SENTENCES)
def test_the_last_sentence_is_never_a_candidate_among_several(pool: list[str], last: str) -> None:
    assert last not in candidates({"question": pool}, "question", last)
