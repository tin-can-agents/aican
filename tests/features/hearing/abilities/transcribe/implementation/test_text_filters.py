from aican.features.hearing.abilities.transcribe.implementation.text_filters import HallucinationFilter
from aican.features.hearing.domain.noise import Hallucinations

HALLUCINATIONS = HallucinationFilter(Hallucinations(texts=frozenset({"thank you"}), prefixes=("subtitles by",)))


def test_a_hallucination_is_dropped() -> None:
    assert HALLUCINATIONS("Thank you.") is None


def test_words_starting_like_a_hallucination_are_dropped() -> None:
    assert HALLUCINATIONS("Subtitles by the community") is None


def test_the_speakers_words_pass_the_hallucination_filter_unchanged() -> None:
    assert HALLUCINATIONS("How far along are you?") == "How far along are you?"
