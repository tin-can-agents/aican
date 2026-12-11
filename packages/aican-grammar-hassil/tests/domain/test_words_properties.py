from typing import Final

from aican_grammar.vocabulary import Named
from aican_grammar_hassil.domain.words import channel_words, names
from hypothesis import given
from hypothesis import strategies as st

TEXTS: Final = st.lists(st.text()).map(tuple)
NAMED: Final = st.lists(st.builds(Named, alias=st.text(), domains=TEXTS)).map(tuple)


@given(NAMED)
def test_there_is_one_word_per_tool_and_domain(named: tuple[Named, ...]) -> None:
    assert len(names(named)) == sum(len(each.domains) for each in named)


@given(st.dictionaries(st.text(), TEXTS), st.dictionaries(st.text(), st.text()))
def test_every_word_means_the_channel_it_belongs_to(
    channels: dict[str, tuple[str, ...]], domains: dict[str, str]
) -> None:
    assert all(word in channels[channel] for word, channel, _ in channel_words(channels, domains))
