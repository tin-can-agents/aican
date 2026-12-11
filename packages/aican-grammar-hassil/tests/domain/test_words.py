from aican_grammar.vocabulary import Named
from aican_grammar_hassil.domain.words import channel_words, names


def test_a_tool_is_named_in_each_of_its_domains() -> None:
    assert names((Named(alias="Player", domains=("media_player", "light")),)) == (
        ("Player", "Player", {"domain": "media_player"}),
        ("Player", "Player", {"domain": "light"}),
    )


def test_a_tool_of_no_domain_is_not_named() -> None:
    assert names((Named(alias="Timer", domains=()),)) == ()


def test_every_word_of_a_channel_means_it() -> None:
    assert channel_words({"alarm": ("alarm", "clock")}, {"stop": "media_player"}) == (
        ("alarm", "alarm", {"domain": "media_player"}),
        ("clock", "alarm", {"domain": "media_player"}),
    )


def test_a_channel_is_named_once_in_each_domain() -> None:
    domains = {"stop": "media_player", "pause": "media_player", "off": "light"}
    assert channel_words({"programs": ("music",)}, domains) == (
        ("music", "programs", {"domain": "media_player"}),
        ("music", "programs", {"domain": "light"}),
    )
