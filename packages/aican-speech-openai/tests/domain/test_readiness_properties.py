from aican_speech_openai.domain.readiness import Readiness, changes
from hypothesis import given
from hypothesis import strategies as st


@given(was=st.one_of(st.none(), st.booleans()), ready=st.booleans())
def test_news_changes_the_readiness_exactly_when_it_differs(*, was: Readiness, ready: bool) -> None:
    assert changes(was, ready=ready) == (was != ready)
