from typing import Final

from aican.features.control.abilities.recognize_orders.domain.approximation import (
    Approximation,
    approximable,
    closest,
    likeness,
)
from tests.features.control.abilities.recognize_orders.domain.test_standards import STANDARDS

PAUSING: Final = "mets la musique en pause"
SENTENCES: Final = ("reprends la musique", PAUSING, "arrête la musique")


def test_words_that_sound_like_an_order_are_close_to_it() -> None:
    assert closest("mais la musique en pose.", SENTENCES, 0.82) == Approximation(sentence=PAUSING, score=0.8333)


def test_a_sentence_of_conversation_is_close_to_no_order() -> None:
    assert closest("Pas de musique.", SENTENCES, 0.82) is None


def test_words_below_the_least_closeness_are_close_to_no_order() -> None:
    assert closest("mais la musique en pose.", SENTENCES, 0.9) is None


def test_no_sentence_is_close_to_nothing() -> None:
    assert closest("mets la musique en pause", (), 0.5) is None


def test_the_same_words_however_written_are_wholly_alike() -> None:
    assert likeness("Mets la musique en pause !", PAUSING) == 1.0


def test_words_of_another_count_are_not_alike() -> None:
    assert likeness("pas de musique", "pause musique") == 0.0


def test_nothing_heard_is_not_alike() -> None:
    assert likeness("...", "") == 0.0


def test_one_word_far_from_its_place_lowers_the_likeness_more_than_the_whole() -> None:
    assert likeness("pas de musique", "pause le musique") == 0.75


def test_an_order_the_bridge_can_undo_may_be_approximated() -> None:
    assert approximable("HassMediaPause", STANDARDS)


def test_an_order_the_bridge_cannot_undo_is_never_approximated() -> None:
    assert not approximable("stop", STANDARDS)


def test_quitting_a_tool_is_never_approximated() -> None:
    assert not approximable("quit", STANDARDS)


def test_the_voice_louder_may_be_approximated() -> None:
    assert approximable("speak_louder", STANDARDS)


def test_resuming_the_conversation_is_never_approximated() -> None:
    assert not approximable("resume", STANDARDS)


def test_an_intent_outside_the_standards_is_never_approximated() -> None:
    assert not approximable("unknown", STANDARDS)
