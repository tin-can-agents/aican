from aican_grammar.vocabulary import Intent
from aican_grammar_hassil.domain.intents import heard_intent


def test_an_intent_is_heard_with_its_tool() -> None:
    assert heard_intent("stop", {"name": "Player"}) == Intent(name="stop", tool="Player", channel=None, slots=())


def test_an_intent_is_heard_with_its_channel() -> None:
    assert heard_intent("stop", {"channel": "alarm"}) == Intent(name="stop", tool=None, channel="alarm", slots=())


def test_the_numbers_heard_are_its_slots() -> None:
    assert heard_intent("set", {"volume": 40, "name": "Player", "rate": 0.5}) == Intent(
        name="set", tool="Player", channel=None, slots=(("volume", 40.0), ("rate", 0.5))
    )


def test_a_tool_named_by_a_number_is_named_by_its_text() -> None:
    assert heard_intent("stop", {"name": 7}).tool == "7"
