import pytest

from aican.features.hearing.abilities.transcribe.implementation.text_filters import (
    HallucinationFilter,
    OwnWordsFilter,
)
from aican.features.hearing.domain.noise import Hallucinations

HALLUCINATIONS = HallucinationFilter(Hallucinations(texts=frozenset({"thank you"}), prefixes=("subtitles by",)))


def said_by_the_bridge(text: str, /) -> bool:
    return text == "Looking in your notes."


OWN_WORDS = OwnWordsFilter(said_by_the_bridge)


def test_a_hallucination_is_dropped() -> None:
    assert HALLUCINATIONS("Thank you.") is None


def test_words_starting_like_a_hallucination_are_dropped() -> None:
    assert HALLUCINATIONS("Subtitles by the community") is None


def test_the_speakers_words_pass_the_hallucination_filter_unchanged() -> None:
    assert HALLUCINATIONS("How far along are you?") == "How far along are you?"


def test_the_bridges_own_words_heard_back_are_dropped() -> None:
    assert OWN_WORDS("Looking in your notes.") is None


def test_the_speakers_words_are_not_taken_for_the_bridges_own() -> None:
    assert OWN_WORDS("How far along are you?") == "How far along are you?"


def test_the_bridges_own_words_heard_back_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = OWN_WORDS("Looking in your notes.")
    assert "dropped 'Looking in your notes.', the bridge's own words heard back" in caplog.text
