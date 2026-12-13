from hypothesis import given
from hypothesis import strategies as st

from aican.features.speaking.domain.text import SHORTEST_SENTENCE, split_sentences

SPOKEN_TEXT = st.text(alphabet=st.characters(categories=["L", "N", "P", "Zs"]))
WORD = st.text(
    alphabet=st.characters(
        categories=["L", "N", "P"],
        exclude_characters="\N{IDEOGRAPHIC FULL STOP}\N{FULLWIDTH QUESTION MARK}\N{FULLWIDTH EXCLAMATION MARK}",
    ),
    min_size=1,
)


def holds_a_letter_or_a_digit(text: str) -> bool:
    return any(character.isalnum() for character in text)


AUDIBLE_WORD = WORD.filter(holds_a_letter_or_a_digit)
SPACES = st.text(alphabet=st.characters(categories=["Zs"]), min_size=1)
SINGLE_SPACED_TEXT = st.lists(AUDIBLE_WORD).map(" ".join)
SPACED_TEXT = st.lists(st.tuples(AUDIBLE_WORD, SPACES).map("".join)).map("".join)


def unspaced(text: str) -> str:
    return "".join(text.split())


def too_short_before_the_last(sentences: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(sentence for sentence in sentences[:-1] if len(sentence) < SHORTEST_SENTENCE)


@given(SPACED_TEXT)
def test_splitting_keeps_every_character_in_order_apart_from_spaces(text: str) -> None:
    assert unspaced(" ".join(split_sentences(text))) == unspaced(text)


@given(SINGLE_SPACED_TEXT)
def test_joining_the_sentences_with_a_space_gives_back_a_single_spaced_text(text: str) -> None:
    assert " ".join(split_sentences(text)) == text


@given(SPOKEN_TEXT)
def test_only_the_last_sentence_may_be_shorter_than_the_shortest_sentence(text: str) -> None:
    assert too_short_before_the_last(split_sentences(text)) == ()


def without_a_letter_or_a_digit(sentences: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(sentence for sentence in sentences if not holds_a_letter_or_a_digit(sentence))


@given(SPOKEN_TEXT)
def test_no_sentence_lacks_a_letter_or_a_digit(text: str) -> None:
    assert without_a_letter_or_a_digit(split_sentences(text)) == ()
