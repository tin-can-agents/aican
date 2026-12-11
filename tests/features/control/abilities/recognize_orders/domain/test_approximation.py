from typing import Final

from aican.features.control.abilities.recognize_orders.domain.approximation import (
    Approximation,
    approximable,
    approximated,
    closest,
    likeness,
)
from aican.features.control.abilities.recognize_orders.domain.direct_orders import Intent, NotAnOrder, OnChannel
from aican.features.control.abilities.recognize_orders.domain.repertoire import Repertoire, ToolCommands
from tests.features.control.abilities.recognize_orders.domain.test_standards import (
    PLAYER,
    STANDARDS,
    command,
    order,
)

PAUSING: Final = "mets la musique en pause"
SENTENCES: Final = ("reprends la musique", PAUSING, "arrête la musique")


def test_words_that_sound_like_an_order_are_close_to_it() -> None:
    assert closest("mais la musique en pose.", SENTENCES, 0.82) == Approximation(sentence=PAUSING, score=0.8333)


def test_a_sentence_of_conversation_is_close_to_no_order() -> None:
    assert closest("Pas de musique.", SENTENCES, 0.82) is None


def test_words_exactly_at_the_least_closeness_are_close_to_their_order() -> None:
    assert closest("mais la musique en pose.", SENTENCES, 0.8333) == Approximation(sentence=PAUSING, score=0.8333)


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


PAUSE: Final = command(f"{PLAYER}.Pause")
STOP: Final = command(f"{PLAYER}.Stop")
PLAY: Final = command(f"{PLAYER}.Play")
TOOLS: Final = Repertoire(
    tools=(ToolCommands(alias="Player", commands=(PAUSE, PLAY, STOP), auto={}, undo={}, orders={}),),
    standards=STANDARDS,
)


def intent(name: str, tool: str | None = "Player", channel: str | None = None) -> Intent:
    return Intent(name=name, tool=tool, channel=channel, slots=())


def test_a_close_sentence_of_an_order_that_can_be_undone_is_that_order() -> None:
    assert approximated(intent("HassMediaPause"), "pause Player", TOOLS) == order("Player", PAUSE)


def test_a_close_sentence_of_an_order_aimed_at_a_channel_is_that_order() -> None:
    assert approximated(intent("HassMediaPause", None, "programs"), "pause the music", TOOLS) == OnChannel(
        intent="HassMediaPause", channel="programs", slots=()
    )


def test_a_close_sentence_of_an_order_that_cannot_be_undone_is_no_order() -> None:
    assert approximated(intent("stop"), "stop Player", TOOLS) == NotAnOrder()


def test_a_close_sentence_the_grammar_does_not_recognise_is_no_order() -> None:
    assert approximated(None, "pause Player", TOOLS) == NotAnOrder()


def test_a_close_sentence_of_an_order_that_cannot_run_is_no_order() -> None:
    assert approximated(intent("HassMediaPause", "Ghost"), "pause Ghost", TOOLS) == NotAnOrder()
