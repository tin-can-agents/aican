from hypothesis import given
from hypothesis import strategies as st

from aican.features.control.abilities.recognize_orders.domain.approximation import closest, likeness

WORDS = st.from_regex(r"[a-zé]{1,8}( [a-zé]{1,8}){0,4}", fullmatch=True)
SENTENCES = st.lists(WORDS, max_size=5)
LEAST = st.floats(min_value=0.0, max_value=1.0)


def score_of(heard: str, sentences: list[str], least: float) -> float:
    found = closest(heard, sentences, least)
    return least if found is None else found.score


def sentence_of(heard: str, sentences: list[str], least: float) -> str | None:
    found = closest(heard, sentences, least)
    return None if found is None else found.sentence


@given(WORDS)
def test_words_are_wholly_like_themselves(words: str) -> None:
    assert likeness(words, words) == 1.0


@given(WORDS, WORDS)
def test_a_likeness_lies_between_nothing_and_whole(heard: str, sentence: str) -> None:
    assert 0.0 <= likeness(heard, sentence) <= 1.0


@given(WORDS, SENTENCES, LEAST)
def test_the_closest_sentence_is_never_below_the_least_closeness(
    heard: str, sentences: list[str], least: float
) -> None:
    assert score_of(heard, sentences, least) >= least


@given(WORDS, SENTENCES, LEAST)
def test_the_closest_sentence_is_one_of_the_sentences(heard: str, sentences: list[str], least: float) -> None:
    assert sentence_of(heard, sentences, least) in {*sentences, None}


@given(WORDS, SENTENCES)
def test_words_among_the_sentences_are_closest_to_themselves(heard: str, sentences: list[str]) -> None:
    assert score_of(heard, [*sentences, heard], 1.0) == 1.0
