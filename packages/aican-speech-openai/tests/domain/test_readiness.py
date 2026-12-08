import pytest
from aican_speech_openai.domain.readiness import UNKNOWN, changes


@pytest.mark.parametrize("ready", [True, False])
def test_the_first_news_is_a_change(*, ready: bool) -> None:
    assert changes(UNKNOWN, ready=ready)


@pytest.mark.parametrize("ready", [True, False])
def test_the_same_news_again_is_no_change(*, ready: bool) -> None:
    assert not changes(ready, ready=ready)


@pytest.mark.parametrize("ready", [True, False])
def test_the_opposite_news_is_a_change(*, ready: bool) -> None:
    assert changes(not ready, ready=ready)
