from aican_grammar_hassil.domain.sentences import intents

PLAYERS = {"stop": "media_player"}


def test_an_own_sentence_of_an_intent_is_heard_for_the_tools_of_its_domain() -> None:
    assert intents({}, {"stop": ("stop {name}", "halt {name}")}, PLAYERS) == {
        "stop": {
            "data": [
                {
                    "sentences": ["stop {name}", "halt {name}"],
                    "requires_context": {"domain": ["media_player"]},
                    "metadata": {"aican": True},
                }
            ]
        }
    }


def test_an_own_sentence_of_an_intent_of_no_domain_asks_for_no_context() -> None:
    assert intents({}, {"louder": ("speak louder",)}, PLAYERS) == {
        "louder": {"data": [{"sentences": ["speak louder"], "metadata": {"aican": True}}]}
    }


def test_an_intent_without_a_sentence_is_left_out() -> None:
    assert intents({}, {"stop": ()}, PLAYERS) == {}


def test_a_published_intent_of_a_domain_is_kept() -> None:
    assert intents({"stop": {"data": ["published"]}}, {}, PLAYERS) == {"stop": {"data": ["published"]}}


def test_a_published_intent_of_no_domain_is_left_out() -> None:
    assert intents({"turn_off": {"data": ["published"]}}, {}, PLAYERS) == {}


def test_the_own_sentences_come_after_the_published_ones() -> None:
    assert intents({"stop": {"data": ["published"]}}, {"stop": ("stop",)}, PLAYERS)["stop"]["data"] == [
        "published",
        *intents({}, {"stop": ("stop",)}, PLAYERS)["stop"]["data"],
    ]
