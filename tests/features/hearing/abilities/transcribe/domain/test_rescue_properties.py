from hypothesis import given
from hypothesis import strategies as st

from aican.features.hearing.abilities.transcribe.domain.rescue import Keeping, Said, rescued
from aican.features.hearing.domain.utterance import Dismissed

SOUNDS = st.builds(
    Dismissed,
    voice=st.floats(min_value=0.0, max_value=1.0),
    duration=st.floats(min_value=0.0, max_value=30.0),
    pcm=st.binary(max_size=8),
    ended=st.floats(min_value=0.0, max_value=1e6),
)


def said(sound: Dismissed, text: str, *, keeping: Keeping | None) -> tuple[Said, ...]:
    return tuple(each for each in rescued(sound, text, keeping=keeping) if isinstance(each, Said))


@given(SOUNDS, st.text())
def test_words_worth_nothing_never_reach_the_conversation(sound: Dismissed, text: str) -> None:
    assert said(sound, text, keeping=None) == ()


@given(SOUNDS, st.text(), st.sampled_from(Keeping))
def test_words_worth_keeping_always_reach_the_conversation_once(sound: Dismissed, text: str, keeping: Keeping) -> None:
    assert said(sound, text, keeping=keeping) == (Said(text=text, keeping=keeping),)
