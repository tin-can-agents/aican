from typing import Final

from aican_grammar_hassil.domain.sentences import intents
from hypothesis import given
from hypothesis import strategies as st

INTENTS: Final = st.sampled_from(["stop", "quit", "pause", "louder"])
SENTENCES: Final = st.dictionaries(INTENTS, st.lists(st.text(min_size=1)).map(tuple))
DOMAINS: Final = st.dictionaries(INTENTS, st.just("media_player"))
PUBLISHED: Final = st.dictionaries(INTENTS, st.just({"data": ["published"]}))


@given(PUBLISHED, SENTENCES, DOMAINS)
def test_an_intent_is_known_by_its_own_sentences_or_by_a_published_one_of_a_domain(
    published: dict[str, dict[str, list[str]]], sentences: dict[str, tuple[str, ...]], domains: dict[str, str]
) -> None:
    own = {intent for intent, each in sentences.items() if each}
    assert set(intents(published, sentences, domains)) == own | (set(published) & set(domains))
