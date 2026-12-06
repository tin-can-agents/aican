from hypothesis import given
from hypothesis import strategies as st

from aican.features.speaking.abilities.acknowledge.domain.kinds import (
    NEUTRAL,
    NEUTRAL_QUESTION,
    QUESTION_MARKS,
    fallback,
)

SPACES = st.text(alphabet=" \t\n")


def joined(words: str, mark: str, spaces: str) -> str:
    return words + mark + spaces


def asks_nothing(words: str) -> bool:
    return words.rstrip()[-1:] not in QUESTION_MARKS


QUESTIONS = st.builds(joined, st.text(), st.sampled_from(sorted(QUESTION_MARKS)), SPACES)
STATEMENTS = st.text().filter(asks_nothing)


@given(QUESTIONS)
def test_a_question_always_falls_back_on_the_neutral_question_pool(words: str) -> None:
    assert fallback(words) == NEUTRAL_QUESTION


@given(STATEMENTS)
def test_words_that_ask_nothing_always_fall_back_on_the_neutral_pool(words: str) -> None:
    assert fallback(words) == NEUTRAL
