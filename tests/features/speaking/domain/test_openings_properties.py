from hypothesis import given
from hypothesis import strategies as st

from aican.features.speaking.domain.openings import without_opening
from aican.features.speaking.domain.text_stages import Trimmed

OPENINGS = ("okay", "you're right", "yes", "ok")
CONJUNCTIONS = ("and", "but")
PUNCTUATION = ",.!:;\N{EM DASH}\N{EN DASH}\N{ARABIC COMMA}\N{DEVANAGARI DANDA}"
ANY_TEXT = st.text(alphabet=st.characters(categories=["L", "N", "P", "Zs"]))
TEXT_WITHOUT_AN_OPENING = st.text(alphabet=st.characters(categories=["L", "N", "P", "Zs"], exclude_characters="oOyYkK"))
REST = st.builds(
    "".join,
    st.tuples(st.sampled_from("cdfghjlmpqrtvwxz"), st.text(alphabet=st.characters(categories=["L", "N", "P", "Zs"]))),
)


def kept(text: str) -> str:
    match without_opening(text, openings=OPENINGS, conjunctions=CONJUNCTIONS):
        case Trimmed(kept=left):
            return left
        case str() as left:
            return left


def capitalised(text: str) -> str:
    return text[:1].upper() + text[1:]


@given(TEXT_WITHOUT_AN_OPENING)
def test_a_text_that_starts_with_no_listed_opening_comes_out_unchanged(text: str) -> None:
    assert kept(text) == text


@given(ANY_TEXT.filter(str.strip))
def test_a_text_that_says_something_never_comes_out_empty(text: str) -> None:
    assert kept(text).strip()


@given(ANY_TEXT)
def test_what_is_kept_is_the_end_of_the_text_but_for_its_first_letter(text: str) -> None:
    assert text.endswith(kept(text)[1:])


@given(st.sampled_from(OPENINGS), st.sampled_from(PUNCTUATION), st.sampled_from(("", " ", "  ")), REST)
def test_an_opening_its_punctuation_and_a_rest_give_the_rest_capitalised(
    opening: str, punctuation: str, space: str, rest: str
) -> None:
    assert kept(f"{opening.capitalize()}{punctuation}{space}{rest}") == capitalised(rest)
