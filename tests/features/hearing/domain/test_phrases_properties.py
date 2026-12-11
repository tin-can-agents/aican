from hypothesis import given
from hypothesis import strategies as st

from aican.features.hearing.domain.phrases import is_said


@given(phrases=st.lists(st.text(alphabet="abc '", min_size=1), min_size=1), mark=st.sampled_from(["", ".", "!", " ?"]))
def test_every_phrase_is_recognised_with_the_punctuation_whisper_adds(phrases: list[str], mark: str) -> None:
    assert all(is_said(phrase.capitalize() + mark, frozenset(phrases)) for phrase in phrases)
