from dataclasses import dataclass, replace
from itertools import accumulate, takewhile


@dataclass(frozen=True, slots=True, kw_only=True)
class Frame:
    pcm: bytes
    loud: bool
    probable: bool
    at: float
    duration: float


@dataclass(frozen=True, slots=True, kw_only=True)
class UtteranceRules:
    silence: float
    longest: float
    shortest_voice: float
    preroll: float
    barge_in: float
    barge_window: float
    voice_lag: float
    short_pause: float | None
    unfinished_silence: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Kept:
    pcm: bytes
    ended: float
    turn_probability: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Dismissed:
    voice: float
    duration: float
    pcm: bytes
    ended: float


type Closing = Kept | Dismissed


@dataclass(frozen=True, slots=True, kw_only=True)
class Listening:
    utterance: tuple[Frame, ...]
    sound: tuple[Frame, ...]
    preroll: tuple[Frame, ...]
    recent: tuple[Frame, ...]
    last_voice_at: float | None
    checked_at: float | None
    unfinished_at: float | None
    turn_probability: float | None


NOTHING_HEARD = Listening(
    utterance=(),
    sound=(),
    preroll=(),
    recent=(),
    last_voice_at=None,
    checked_at=None,
    unfinished_at=None,
    turn_probability=None,
)


def is_voiced(frame: Frame) -> bool:
    return frame.loud and frame.probable


def _duration(frames: tuple[Frame, ...]) -> float:
    return sum(frame.duration for frame in frames)


def _voice_duration(frames: tuple[Frame, ...]) -> float:
    return sum(frame.duration for frame in frames if is_voiced(frame))


def _latest(frames: tuple[Frame, ...], at_least: float) -> tuple[Frame, ...]:
    totals = accumulate(frame.duration for frame in reversed(frames))
    kept = next((count for count, total in enumerate(totals, start=1) if total >= at_least), len(frames))
    return frames[len(frames) - kept :]


def _credited(frames: tuple[Frame, ...], frame: Frame, lag: float) -> tuple[Frame, ...]:
    if not frame.probable:
        return frames
    lagging = len(tuple(takewhile(lambda each: frame.at - each.at < lag, reversed(frames))))
    cut = len(frames) - lagging
    return (*frames[:cut], *(replace(each, probable=True) for each in frames[cut:]))


def _on_voice(state: Listening, start: tuple[Frame, ...], frame: Frame) -> Listening:
    utterance = (*start, frame)
    last = max(each.at for each in utterance if is_voiced(each))
    return replace(state, utterance=utterance, sound=(), preroll=(), last_voice_at=last)


def _on_sound(state: Listening, frame: Frame, rules: UtteranceRules) -> Listening:
    if frame.loud:
        return replace(state, sound=(*(state.sound or state.preroll), frame), preroll=())
    if state.sound:
        return replace(state, sound=(*state.sound, frame))
    return replace(state, preroll=_latest((*state.preroll, frame), rules.preroll))


def _without_voice(state: Listening, frame: Frame, rules: UtteranceRules) -> Listening:
    start = state.sound or state.preroll
    if any(is_voiced(each) for each in (*start, frame)):
        return _on_voice(state, start, frame)
    return _on_sound(state, frame, rules)


def _within(frames: tuple[Frame, ...], now: float, window: float) -> tuple[Frame, ...]:
    return tuple(frame for frame in frames if now - frame.at < window)


def _lagging(state: Listening, frame: Frame, rules: UtteranceRules) -> Listening:
    return replace(
        state,
        utterance=_credited(state.utterance, frame, rules.voice_lag),
        sound=_credited(state.sound, frame, rules.voice_lag),
        recent=_credited(state.recent, frame, rules.voice_lag),
    )


def hear(state: Listening, frame: Frame, rules: UtteranceRules) -> Listening:
    credited = _lagging(state, frame, rules)
    remembered = replace(credited, recent=_within((*credited.recent, frame), frame.at, rules.barge_window))
    if remembered.utterance:
        return _on_voice(remembered, remembered.utterance, frame)
    return _without_voice(remembered, frame, rules)


def is_speaking(state: Listening, rules: UtteranceRules) -> bool:
    return _voice_duration(state.recent) >= rules.barge_in


def silent_for(state: Listening, now: float) -> float:
    return 0.0 if state.last_voice_at is None else now - state.last_voice_at


def utterance_audio(state: Listening) -> bytes:
    return b"".join(frame.pcm for frame in state.utterance)


def needs_turn_check(state: Listening, now: float, rules: UtteranceRules) -> bool:
    paused = rules.short_pause is not None and silent_for(state, now) >= rules.short_pause
    return bool(state.utterance) and paused and state.checked_at != state.last_voice_at


def turn_checked(state: Listening, *, probability: float, finished: bool) -> Listening:
    return replace(
        state,
        checked_at=state.last_voice_at,
        unfinished_at=None if finished else state.last_voice_at,
        turn_probability=probability,
    )


def _turn_probability(state: Listening) -> float | None:
    return state.turn_probability if state.checked_at == state.last_voice_at else None


def _silence(state: Listening, rules: UtteranceRules) -> float:
    unfinished = state.unfinished_at is not None and state.unfinished_at == state.last_voice_at
    if unfinished and rules.unfinished_silence is not None:
        return rules.unfinished_silence
    return rules.silence


def _is_over(state: Listening, now: float, rules: UtteranceRules) -> bool:
    return silent_for(state, now) > _silence(state, rules) or _duration(state.utterance) >= rules.longest


def _last_loud(frames: tuple[Frame, ...]) -> float:
    return max(frame.at for frame in frames if frame.loud)


def _dismissed(frames: tuple[Frame, ...]) -> Dismissed:
    return Dismissed(
        voice=_voice_duration(frames),
        duration=_duration(frames),
        pcm=b"".join(frame.pcm for frame in frames),
        ended=_last_loud(frames),
    )


def _sound_is_over(state: Listening, now: float, rules: UtteranceRules) -> bool:
    return now - _last_loud(state.sound) > rules.silence or _duration(state.sound) >= rules.longest


def _close_sound(state: Listening, now: float, rules: UtteranceRules) -> tuple[Listening, Closing | None]:
    if not state.sound or not _sound_is_over(state, now, rules):
        return state, None
    return replace(state, sound=()), _dismissed(state.sound)


def close(state: Listening, now: float, rules: UtteranceRules, *, finished: bool) -> tuple[Listening, Closing | None]:
    if not state.utterance:
        return _close_sound(state, now, rules)
    if not (finished or _is_over(state, now, rules)):
        return state, None
    voice = _voice_duration(state.utterance)
    closing = (
        Kept(
            pcm=utterance_audio(state),
            ended=max(frame.at for frame in state.utterance if is_voiced(frame)),
            turn_probability=_turn_probability(state),
        )
        if voice >= rules.shortest_voice
        else _dismissed(state.utterance)
    )
    return replace(state, utterance=(), recent=()), closing
