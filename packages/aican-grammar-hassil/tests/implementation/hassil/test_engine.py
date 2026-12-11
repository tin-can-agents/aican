from typing import Final

import pytest
from aican_grammar.vocabulary import Intent, Named, Vocabulary
from aican_grammar_hassil.implementation.hassil.engine import hassil_grammar

NAMED: Final = (Named(alias="Player", domains=("media_player",)), Named(alias="Timer", domains=()))
OWN: Final = {
    "stop": ("stop {name}", "stop [the] {channel}"),
    "quit": ("quit {name}",),
    "HassMediaPause": ("hush [the] {channel}",),
    "speak_louder": ("speak louder",),
    "empty": (),
}
CHANNELS: Final = {"programs": ("music",), "alarm": ("alarm", "alarm clock")}
INTENTS: Final = (
    "HassMediaPause",
    "HassMediaUnpause",
    "HassMediaNext",
    "HassMediaPrevious",
    "HassSetVolume",
    "stop",
    "quit",
)
DOMAINS: Final[dict[str, str]] = dict.fromkeys(INTENTS, "media_player")
PACKS: Final = ("ar", "de", "en", "es", "fr", "hi", "it", "nl", "pt")


def heard(language: str, text: str) -> Intent | None:
    return hassil_grammar(
        Vocabulary(language=language, sentences=OWN, domains=DOMAINS, names=NAMED, channels=CHANNELS)
    )(text)


def test_a_sentence_of_home_assistant_names_its_intent_and_tool() -> None:
    assert heard("en", "pause the Player") == Intent(channel=None, name="HassMediaPause", tool="Player", slots=())


def test_a_french_sentence_of_home_assistant_is_heard_too() -> None:
    assert heard("fr", "mets Player en pause") == Intent(channel=None, name="HassMediaPause", tool="Player", slots=())


def test_a_number_heard_comes_with_its_slot() -> None:
    assert heard("en", "set Player volume to 40%") == Intent(
        channel=None, name="HassSetVolume", tool="Player", slots=(("volume_level", 40.0),)
    )


def test_an_own_sentence_adds_an_intent() -> None:
    assert heard("en", "stop Player") == Intent(channel=None, name="stop", tool="Player", slots=())


def test_an_own_sentence_of_an_intent_of_no_domain_is_heard_without_a_tool() -> None:
    assert heard("en", "speak louder") == Intent(name="speak_louder", tool=None, channel=None, slots=())


def test_an_own_sentence_of_an_intent_of_no_domain_is_heard_when_no_tool_is_named() -> None:
    grammar = hassil_grammar(Vocabulary(language="en", sentences=OWN, domains=DOMAINS, names=(), channels=CHANNELS))
    assert grammar("speak louder") == Intent(name="speak_louder", tool=None, channel=None, slots=())


def test_an_own_sentence_may_name_a_channel_instead_of_a_tool() -> None:
    assert heard("en", "stop the alarm") == Intent(name="stop", tool=None, channel="alarm", slots=())


def test_every_word_of_a_channel_names_it() -> None:
    assert heard("en", "stop the alarm clock") == Intent(name="stop", tool=None, channel="alarm", slots=())


def test_an_own_sentence_of_a_standard_intent_names_its_channel() -> None:
    assert heard("en", "hush the music") == Intent(name="HassMediaPause", tool=None, channel="programs", slots=())


def test_an_own_sentence_of_a_standard_intent_keeps_the_sentences_of_home_assistant() -> None:
    assert heard("en", "pause the Player") == Intent(name="HassMediaPause", tool="Player", channel=None, slots=())


def test_a_word_that_names_no_channel_is_not_heard() -> None:
    assert heard("en", "stop the kettle") is None


def test_a_tool_outside_the_domain_of_an_intent_is_not_heard() -> None:
    assert heard("en", "stop Timer") is None


def test_an_intent_outside_the_standards_is_left_out() -> None:
    assert heard("en", "turn off Player") is None


def test_a_sentence_without_a_name_is_an_intent_without_a_tool() -> None:
    assert heard("en", "pause") == Intent(channel=None, name="HassMediaPause", tool=None, slots=())


def test_a_volume_without_a_name_comes_with_its_slot() -> None:
    assert heard("fr", "règle le volume à 30%") == Intent(
        channel=None, name="HassSetVolume", tool=None, slots=(("volume_level", 30.0),)
    )


def test_a_sentence_without_a_name_but_with_a_place_is_not_heard() -> None:
    assert heard("en", "pause in the kitchen") is None


UNNAMED_FR: Final = (
    ("pause", "HassMediaPause"),
    ("mets la musique en pause", "HassMediaPause"),
    ("reprends la musique", "HassMediaUnpause"),
    ("suivant", "HassMediaNext"),
    ("chanson suivante", "HassMediaNext"),
    ("précédent", "HassMediaPrevious"),
)


@pytest.mark.parametrize(("text", "intent"), UNNAMED_FR)
def test_french_orders_without_a_name_are_heard(text: str, intent: str) -> None:
    assert heard("fr", text) == Intent(channel=None, name=intent, tool=None, slots=())


def test_a_language_home_assistant_does_not_know_keeps_the_own_sentences() -> None:
    assert heard("xx", "quit Player") == Intent(channel=None, name="quit", tool="Player", slots=())


@pytest.mark.parametrize("language", PACKS)
def test_every_language_of_the_packs_is_heard_without_a_missing_list(language: str) -> None:
    assert heard(language, "Player Player Player") is None


def sentences_of(language: str) -> tuple[str, ...]:
    return hassil_grammar(
        Vocabulary(language=language, sentences=OWN, domains=DOMAINS, names=NAMED, channels=CHANNELS)
    ).sentences


def test_the_own_sentences_are_spelled_out_with_every_word_of_their_lists_and_the_tools_in_a_domain() -> None:
    assert sentences_of("en") == (
        "stop Player",
        "stop the music",
        "stop the alarm",
        "stop the alarm clock",
        "stop music",
        "stop alarm",
        "stop alarm clock",
        "quit Player",
        "hush the music",
        "hush the alarm",
        "hush the alarm clock",
        "hush music",
        "hush alarm",
        "hush alarm clock",
        "speak louder",
    )
