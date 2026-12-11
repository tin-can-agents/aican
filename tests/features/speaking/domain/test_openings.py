import pytest

from aican.features.speaking.domain.openings import OPENING_ACKNOWLEDGEMENT, without_opening
from aican.features.speaking.domain.text_stages import Trimmed

OPENINGS = ("okay", "got it", "noted", "understood", "you're right", "yes", "ok", "sí", "ठीक है", "حسنا")
TYPOGRAPHIC = "you\N{RIGHT SINGLE QUOTATION MARK}re right"
CONJUNCTIONS = ("and", "but", "so", "और", "لكن")


def stripped(text: str) -> str | Trimmed:
    return without_opening(text, openings=OPENINGS, conjunctions=CONJUNCTIONS)


def kept(text: str) -> str:
    match stripped(text):
        case Trimmed(kept=left):
            return left
        case str() as left:
            return left


@pytest.mark.parametrize(
    ("reply", "left"),
    [
        ("Okay, I am running the tests.", "I am running the tests."),
        ("Understood. The file is fixed.", "The file is fixed."),
        ("Noted: I am on it.", "I am on it."),
        ("Noted; the branch is ready.", "The branch is ready."),
        ("Ok\N{EM DASH} here is the rest.", "Here is the rest."),
        ("Ok\N{EN DASH} here is the rest.", "Here is the rest."),
        ("Yes! It is done.", "It is done."),
        ("Understood... Looking now.", "Looking now."),
    ],
)
def test_an_opening_acknowledgement_followed_by_punctuation_is_removed(reply: str, left: str) -> None:
    assert kept(reply) == left


@pytest.mark.parametrize(
    "reply",
    [
        "You're right to point it out, but the test passes.",
        "Okaying it now.",
        "Got it?",
        "Noted ! I am on it.",
        "Ok \N{EM DASH} here is the rest.",
        "The tests pass. Okay, moving on.",
        "Yes.",
        "You're right, and",
        "Perfect, running it.",
        "",
    ],
)
def test_a_reply_without_an_opening_to_remove_stays_unchanged(reply: str) -> None:
    assert stripped(reply) == reply


def test_a_conjunction_right_after_the_opening_goes_with_it() -> None:
    assert kept("Got it, and I am running the suite again.") == "I am running the suite again."


def test_but_after_the_opening_goes_with_it_too() -> None:
    assert kept("You're right, but I do not agree.") == "I do not agree."


def test_a_word_that_only_begins_like_a_conjunction_stays() -> None:
    assert kept("Okay, sometimes it fails.") == "Sometimes it fails."


def test_a_conjunction_is_removed_once() -> None:
    assert kept("Okay, and and there it is.") == "And there it is."


def test_the_opening_is_found_whatever_its_case() -> None:
    assert kept("YOU'RE RIGHT, it is fixed.") == "It is fixed."


def test_the_conjunction_is_found_whatever_its_case() -> None:
    assert kept("Got it, But not all of it.") == "Not all of it."


def test_a_typographic_apostrophe_in_the_reply_matches_a_straight_one_in_the_list() -> None:
    assert kept(f"{TYPOGRAPHIC.capitalize()}, it is fixed.") == "It is fixed."


def test_a_straight_apostrophe_in_the_reply_matches_a_typographic_one_in_the_list() -> None:
    assert without_opening("You're right, it is fixed.", openings=(TYPOGRAPHIC,), conjunctions=()) == Trimmed(
        kept="It is fixed.", removed="You're right,", reason=OPENING_ACKNOWLEDGEMENT
    )


def test_the_trim_names_the_opening_and_its_punctuation() -> None:
    assert stripped("  Okay,  running it.") == Trimmed(
        kept="Running it.", removed="Okay,", reason=OPENING_ACKNOWLEDGEMENT
    )


def test_the_trim_names_the_conjunction_removed_with_the_opening() -> None:
    assert stripped("You're right, but no.") == Trimmed(
        kept="No.", removed="You're right, but", reason=OPENING_ACKNOWLEDGEMENT
    )


def test_an_opening_that_starts_a_longer_one_does_not_hide_it() -> None:
    assert without_opening("Got it, running.", openings=("got", "got it"), conjunctions=()) == Trimmed(
        kept="Running.", removed="Got it,", reason=OPENING_ACKNOWLEDGEMENT
    )


def test_inverted_marks_before_the_opening_go_with_it() -> None:
    assert kept("\N{INVERTED EXCLAMATION MARK}Sí! Ya está.") == "Ya está."


def test_a_script_without_case_keeps_its_first_letter() -> None:
    assert kept("ठीक है, मैं परीक्षण चलाता हूँ।") == "मैं परीक्षण चलाता हूँ।"


def test_the_danda_ends_an_opening() -> None:
    assert kept("ठीक है। मैं परीक्षण चलाता हूँ।") == "मैं परीक्षण चलाता हूँ।"


def test_the_arabic_comma_ends_an_opening() -> None:
    assert kept("حسنا، لكن سأبدأ الآن.") == "سأبدأ الآن."


def test_a_letter_whose_capital_is_two_letters_stays_as_it_is() -> None:
    assert kept("Ok, \N{LATIN SMALL LETTER SHARP S}tep.") == "\N{LATIN SMALL LETTER SHARP S}tep."


def test_without_openings_no_punctuation_is_taken_for_one() -> None:
    assert without_opening(", running it.", openings=(), conjunctions=CONJUNCTIONS) == ", running it."
