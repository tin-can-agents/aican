from dataclasses import replace
from functools import reduce
from itertools import accumulate

from hypothesis import given
from hypothesis import strategies as st

from aican.features.hearing.domain.utterance import (
    NOTHING_HEARD,
    Frame,
    Kept,
    Listening,
    UtteranceRules,
    close,
    hear,
    utterance_audio,
)

RULES = UtteranceRules(
    silence=0.8,
    longest=30.0,
    shortest_voice=0.3,
    preroll=0.3,
    barge_in=0.5,
    barge_window=1.0,
    voice_lag=0.2,
    short_pause=None,
    unfinished_silence=None,
)
GAPS = st.lists(st.floats(min_value=0.0, max_value=2.0), max_size=200)


def silent_frames(gaps: list[float]) -> list[Frame]:
    return [Frame(pcm=bytes(1920), loud=False, probable=False, at=at, duration=0.02) for at in accumulate(gaps)]


def kept_utterances(frames: list[Frame], rules: UtteranceRules = RULES) -> list[Kept]:
    def step(result: tuple[Listening, list[Kept]], frame: Frame) -> tuple[Listening, list[Kept]]:
        state, closing = close(hear(result[0], frame, rules), frame.at, rules, finished=False)
        return state, [*result[1], closing] if isinstance(closing, Kept) else result[1]

    return reduce(step, frames, (NOTHING_HEARD, []))[1]


@given(GAPS)
def test_silence_never_makes_an_utterance_whatever_its_rhythm(gaps: list[float]) -> None:
    assert kept_utterances(silent_frames(gaps)) == []


LOUDNESS = st.lists(st.booleans(), max_size=200)
LAGS = st.floats(min_value=0.0, max_value=2.0)


def unscored_frames(loudness: list[bool]) -> list[Frame]:
    return [
        Frame(pcm=bytes(1920), loud=loud, probable=False, at=(index + 1) * 0.02, duration=0.02)
        for index, loud in enumerate(loudness)
    ]


@given(LOUDNESS, LAGS)
def test_a_sound_never_scored_as_voice_never_makes_an_utterance_whatever_the_lag(
    loudness: list[bool], lag: float
) -> None:
    rules = replace(RULES, voice_lag=lag)
    assert kept_utterances(unscored_frames(loudness), rules) == []


def quiet_then_loud(quiet: int) -> list[Frame]:
    return [
        *(Frame(pcm=b"q", loud=False, probable=False, at=(index + 1) * 0.02, duration=0.02) for index in range(quiet)),
        Frame(pcm=b"l", loud=True, probable=False, at=(quiet + 1) * 0.02, duration=0.02),
    ]


def voice_after_a_dismissed_sound(quiet: int) -> Listening:
    heard = reduce(lambda state, frame: hear(state, frame, RULES), quiet_then_loud(quiet), NOTHING_HEARD)
    dismissed = close(heard, 10.0, RULES, finished=False)[0]
    return hear(dismissed, Frame(pcm=b"v", loud=True, probable=True, at=11.0, duration=0.02), RULES)


@given(st.integers(min_value=1, max_value=30))
def test_the_audio_before_a_dismissed_sound_never_opens_the_next_utterance(quiet: int) -> None:
    assert utterance_audio(voice_after_a_dismissed_sound(quiet)) == b"v"
