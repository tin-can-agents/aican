from aican.features.hearing.abilities.transcribe.domain.rescue import Begun, Dropped, Ended, Said, Unheard, rescued
from aican.features.hearing.domain.utterance import Dismissed

VOICED = Dismissed(voice=0.12, duration=0.8, pcm=b"stop", ended=1.5)
VOICELESS = Dismissed(voice=0.0, duration=0.8, pcm=b"stop", ended=1.5)


def test_a_dismissed_sound_that_asks_to_stop_ends_its_speech_then_says_its_words() -> None:
    assert rescued(VOICED, "Stop.", stops=True) == (Ended(at=1.5), Said(text="Stop."))


def test_a_dismissed_sound_without_voice_that_asks_to_stop_begins_its_speech_first() -> None:
    assert rescued(VOICELESS, "Stop.", stops=True) == (Begun(at=1.5), Ended(at=1.5), Said(text="Stop."))


def test_a_dismissed_sound_that_does_not_ask_to_stop_stays_dismissed() -> None:
    assert rescued(VOICED, "Oui.", stops=False) == (Dropped(voice=0.12, duration=0.8),)


def test_a_dismissed_sound_without_voice_that_does_not_ask_to_stop_stays_unheard() -> None:
    assert rescued(VOICELESS, "Merci.", stops=False) == (Unheard(duration=0.8),)
