from hypothesis import given
from hypothesis import strategies as st

from aican.features.speaking.abilities.announce.domain.confirmations import Confirmation, Confirmations
from aican.features.speaking.abilities.announce.domain.wording import Wording, every_sentence, sentence_for

SENTENCES = st.text(min_size=1, max_size=10)
NO_ORDER: dict[str, Confirmation] = {}
WORDINGS = st.builds(
    Wording,
    none_at_work=SENTENCES,
    at_work=st.lists(SENTENCES, max_size=6).map(tuple),
    many_at_work=SENTENCES,
    voice_lost=SENTENCES,
    voice_starting=SENTENCES,
    voice_failed=SENTENCES,
    transport_changed=SENTENCES,
    transport_failed=SENTENCES,
    agent_failed=SENTENCES,
    confirmations=st.builds(Confirmations, general=SENTENCES, by_order=st.just(NO_ORDER)),
)


@given(wording=WORDINGS, at_work=st.integers(min_value=0, max_value=20))
def test_every_announcement_is_one_of_the_sentences_voiced_at_startup(*, wording: Wording, at_work: int) -> None:
    assert sentence_for(wording, at_work) in (None, *every_sentence(wording))
