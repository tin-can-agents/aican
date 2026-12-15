from aican.features.hearing.abilities.transcribe.domain.rescue import (
    Begun,
    Dropped,
    Ended,
    Keeping,
    Said,
    Unheard,
    rescued,
)
from aican.features.hearing.domain.utterance import Dismissed

VOICED = Dismissed(voice=0.12, duration=0.8, pcm=b"stop", ended=1.5)
VOICELESS = Dismissed(voice=0.0, duration=0.8, pcm=b"stop", ended=1.5)


def test_a_dismissed_sound_that_asks_to_stop_ends_its_speech_then_says_its_words() -> None:
    assert rescued(VOICED, "Stop.", keeping=Keeping.STOP) == (
        Ended(at=1.5),
        Said(text="Stop.", keeping=Keeping.STOP),
    )


def test_a_dismissed_sound_without_voice_that_asks_to_stop_begins_its_speech_first() -> None:
    assert rescued(VOICELESS, "Stop.", keeping=Keeping.STOP) == (
        Begun(at=1.5),
        Ended(at=1.5),
        Said(text="Stop.", keeping=Keeping.STOP),
    )


def test_a_dismissed_sound_that_says_the_awaited_yes_ends_its_speech_then_says_its_words() -> None:
    assert rescued(VOICED, "Oui.", keeping=Keeping.YES) == (
        Ended(at=1.5),
        Said(text="Oui.", keeping=Keeping.YES),
    )


def test_a_dismissed_sound_worth_nothing_stays_dismissed() -> None:
    assert rescued(VOICED, "Oui.", keeping=None) == (Dropped(voice=0.12, duration=0.8),)


def test_a_dismissed_sound_without_voice_worth_nothing_stays_unheard() -> None:
    assert rescued(VOICELESS, "Merci.", keeping=None) == (Unheard(duration=0.8),)
