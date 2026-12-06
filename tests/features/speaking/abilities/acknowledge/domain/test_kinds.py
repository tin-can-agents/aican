import pytest

from aican.features.speaking.abilities.acknowledge.domain.kinds import NEUTRAL, NEUTRAL_QUESTION, fallback


@pytest.mark.parametrize("words", ["هل انتهيت؟", "終わった\N{FULLWIDTH QUESTION MARK}", "Where are we ?  "])
def test_a_question_in_any_script_falls_back_on_the_neutral_question_pool(words: str) -> None:
    assert fallback(words) == NEUTRAL_QUESTION


def test_a_question_mark_inside_the_words_does_not_make_a_question() -> None:
    assert fallback("Why? Because it works.") == NEUTRAL


def test_empty_words_fall_back_on_the_neutral_pool() -> None:
    assert fallback("") == NEUTRAL


def test_a_statement_falls_back_on_the_neutral_pool() -> None:
    assert fallback("The repository is clean.") == NEUTRAL


def test_a_question_falls_back_on_the_neutral_question_pool() -> None:
    assert fallback("Are the new thresholds on?") == NEUTRAL_QUESTION
