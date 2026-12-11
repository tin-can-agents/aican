import pytest

from aican.features.hearing.domain.phrases import is_said

PHRASES = frozenset({"pause d'écoute", "mets l'écoute en pause"})


@pytest.mark.parametrize(
    "text", ["pause d'écoute", "Pause d'écoute.", "  PAUSE   D\u2019ÉCOUTE !", "Mets l'écoute en pause."]
)
def test_a_phrase_is_said_whatever_its_case_its_punctuation_and_its_apostrophe(text: str) -> None:
    assert is_said(text, PHRASES)


@pytest.mark.parametrize("text", ["", "pause", "pause d'écoute, s'il te plaît", "on a parlé de pause d'écoute"])
def test_other_words_are_not_the_phrase(text: str) -> None:
    assert not is_said(text, PHRASES)


def test_no_phrase_is_never_said() -> None:
    assert not is_said("pause d'écoute", frozenset())
