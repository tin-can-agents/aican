from array import array
from dataclasses import dataclass, replace
from itertools import zip_longest
from typing import TYPE_CHECKING, Final

from aican.features.speaking.abilities.mix.domain.channels import Channel, Flow, Kind, Pausing
from aican.features.speaking.abilities.mix.domain.ducking import FULL, Ducking, DuckingRules, duck, unducked
from aican.features.speaking.abilities.mix.domain.ducking import heard as ducking_heard
from aican.features.speaking.abilities.mix.domain.levels import (
    AS_SET,
    AtLimit,
    Direction,
    amplified,
    bounded,
    stepped,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

PEAK: Final = 32767
TROUGH: Final = -32768
SAMPLE: Final = 2
PAUSED: Final = 0.0


@dataclass(frozen=True, slots=True, kw_only=True)
class Span:
    start: int
    end: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Sound:
    pcm: bytes
    position: int
    start: int
    uninterruptible: tuple[Span, ...]

    @property
    def left(self) -> int:
        return len(self.pcm) - self.position

    @property
    def end(self) -> int:
        return self.start + self.left if self.left else 0


@dataclass(frozen=True, slots=True, kw_only=True)
class Mix:
    channels: Mapping[Kind, Channel]
    sounds: Mapping[Kind, Sound]
    levels: Mapping[Kind, Ducking]
    held: int | None
    listening_paused: bool
    aside: frozenset[Kind]
    offsets: Mapping[Kind, float]


NO_SOUND: Final = Sound(pcm=b"", position=0, start=0, uninterruptible=())


def _flows(mix: Mix, kind: Kind, flow: Flow) -> bool:
    return mix.channels[kind].flow is flow


def _rules_of(channel: Channel, rules: DuckingRules) -> DuckingRules:
    if channel.flow is Flow.IN_TURN:
        return replace(rules, lowered=PAUSED)
    return rules


def _levels(channels: Mapping[Kind, Channel], rules: DuckingRules | None) -> Mapping[Kind, Ducking]:
    if rules is None:
        return {}
    top = max(channel.priority for channel in channels.values())
    return {kind: unducked(_rules_of(channel, rules)) for kind, channel in channels.items() if channel.priority < top}


def empty_mix(*, channels: Mapping[Kind, Channel], ducking: DuckingRules | None, held: int | None) -> Mix:
    return Mix(
        channels=channels,
        sounds={},
        levels=_levels(channels, ducking),
        held=held,
        listening_paused=False,
        aside=frozenset(),
        offsets=dict.fromkeys(channels, AS_SET),
    )


def queued(mix: Mix) -> int:
    return max((sound.end for sound in mix.sounds.values()), default=0)


def left(mix: Mix, kind: Kind) -> int:
    return mix.sounds.get(kind, NO_SOUND).left


def ahead(mix: Mix) -> int:
    return max(
        (sound.end for kind, sound in mix.sounds.items() if _flows(mix, kind, Flow.IN_TURN) and kind not in mix.aside),
        default=0,
    )


def _latest(pcm: bytes, held: int | None) -> bytes:
    if held is None:
        return pcm
    kept = held - held % SAMPLE
    return pcm[len(pcm) - min(len(pcm), kept) :]


def _still_ahead(sound: Sound) -> tuple[Span, ...]:
    return tuple(
        Span(start=max(span.start - sound.position, 0), end=span.end - sound.position)
        for span in sound.uninterruptible
        if span.end > sound.position
    )


def _following(mix: Mix, kind: Kind, sound: Sound, pcm: bytes) -> Sound:
    if _flows(mix, kind, Flow.LIVE):
        return Sound(pcm=_latest(sound.pcm[sound.position :] + pcm, mix.held), position=0, start=0, uninterruptible=())
    if sound.left:
        return replace(sound, pcm=sound.pcm[sound.position :] + pcm, position=0, uninterruptible=_still_ahead(sound))
    start = ahead(mix) if _flows(mix, kind, Flow.IN_TURN) else 0
    return Sound(pcm=pcm, position=0, start=start, uninterruptible=())


def queue(mix: Mix, kind: Kind, pcm: bytes) -> Mix:
    following = _following(mix, kind, mix.sounds.get(kind, NO_SOUND), pcm)
    return replace(mix, sounds={**mix.sounds, kind: following})


def queue_uninterruptible(mix: Mix, kind: Kind, pcm: bytes) -> Mix:
    after = queue(mix, kind, pcm)
    sound = after.sounds[kind]
    span = Span(start=len(sound.pcm) - len(pcm), end=len(sound.pcm))
    insisted = replace(sound, uninterruptible=(*sound.uninterruptible, span))
    return replace(after, sounds={**after.sounds, kind: insisted})


def _below_in_turn(mix: Mix, stopped: Kind, kind: Kind) -> bool:
    in_turn = _flows(mix, stopped, Flow.IN_TURN) and _flows(mix, kind, Flow.IN_TURN)
    lower = mix.channels[kind].priority < mix.channels[stopped].priority
    return in_turn and lower and kind not in mix.aside


def _dropped(mix: Mix, stopped: Kind, kind: Kind) -> bool:
    return kind is stopped or _below_in_turn(mix, stopped, kind)


def _closed_up(mix: Mix, kept: Mapping[Kind, Sound], kind: Kind, sound: Sound) -> Sound:
    if not _flows(mix, kind, Flow.IN_TURN):
        return sound
    before = (
        min(other.end, sound.start)
        for each, other in kept.items()
        if each is not kind and _flows(mix, each, Flow.IN_TURN)
    )
    return replace(sound, start=max(before, default=0))


def drop(mix: Mix, kind: Kind) -> Mix:
    kept = {each: sound for each, sound in mix.sounds.items() if not _dropped(mix, kind, each)}
    return replace(
        mix,
        sounds={each: _closed_up(mix, kept, each, sound) for each, sound in kept.items()},
        aside=mix.aside - {kind},
    )


def stop(mix: Mix, kind: Kind) -> Mix:
    dropped = drop(mix, kind)
    sound = mix.sounds.get(kind, NO_SOUND)
    pcm = b"".join(sound.pcm[sound.position + span.start : sound.position + span.end] for span in _still_ahead(sound))
    return queue_uninterruptible(dropped, kind, pcm) if pcm else dropped


def set_aside(mix: Mix, kind: Kind, *, aside: bool) -> Mix:
    return replace(mix, aside=mix.aside | {kind} if aside else mix.aside - {kind})


def hear(mix: Mix, *, talking: bool) -> Mix:
    return replace(mix, levels={kind: ducking_heard(ducking, talking=talking) for kind, ducking in mix.levels.items()})


def pause_listening(mix: Mix, *, paused: bool) -> Mix:
    return replace(mix, listening_paused=paused)


def _pausing(mix: Mix, kind: Kind) -> Pausing:
    return mix.channels[kind].pausing if mix.listening_paused else Pausing.PASSES


def _waits(mix: Mix, kind: Kind, sound: Sound, size: int) -> bool:
    return _flows(mix, kind, Flow.LIVE) and sound.left < size


def _window(sound: Sound, size: int) -> array[int]:
    lead = min(sound.start, size)
    return array("h", bytes(lead) + sound.pcm[sound.position : sound.position + size - lead])


def _after(sound: Sound, size: int) -> Sound:
    lead = min(sound.start, size)
    return replace(sound, position=min(len(sound.pcm), sound.position + size - lead), start=sound.start - lead)


def _ramped(window: array[int], start: float, end: float) -> Sequence[int]:
    if start == end == FULL:
        return window
    count = len(window)
    return [round(sample * (start + (end - start) * index / count)) for index, sample in enumerate(window)]


def _clipped(*column: int) -> int:
    return max(TROUGH, min(PEAK, sum(column)))


def _summed(windows: list[Sequence[int]]) -> bytes:
    return array("h", (_clipped(*column) for column in zip_longest(*windows, fillvalue=0))).tobytes()


def _due(sound: Sound, size: int) -> bool:
    return bool(sound.left) and sound.start < size


def _sounding(sounds: Mapping[Kind, Sound], size: int) -> tuple[Kind, ...]:
    return tuple(kind for kind, sound in sounds.items() if _due(sound, size))


def _ducks(mix: Mix, above: Kind, below: Kind) -> bool:
    in_turn = _flows(mix, above, Flow.IN_TURN) and _flows(mix, below, Flow.IN_TURN)
    higher = mix.channels[above].priority > mix.channels[below].priority
    return higher and (not in_turn or below in mix.aside)


def _moved(mix: Mix, sounding: tuple[Kind, ...], size: int) -> Mapping[Kind, Ducking]:
    return {
        kind: duck(ducking, voice=any(_ducks(mix, above, kind) for above in sounding), samples=size // SAMPLE)
        for kind, ducking in mix.levels.items()
    }


def _level(levels: Mapping[Kind, Ducking], kind: Kind) -> float:
    ducking = levels.get(kind)
    return FULL if ducking is None else ducking.level


def gain(mix: Mix, kind: Kind) -> float:
    return amplified(mix.channels[kind].gain, mix.offsets[kind])


def _gained(mix: Mix, levels: Mapping[Kind, Ducking], kind: Kind) -> float:
    return gain(mix, kind) * _level(levels, kind)


def _silenced(mix: Mix, kind: Kind, before: Mapping[Kind, Ducking], after: Mapping[Kind, Ducking]) -> bool:
    return not _flows(mix, kind, Flow.LIVE) and not _level(before, kind) and not _level(after, kind)


def _paused(mix: Mix, sounds: Mapping[Kind, Sound], size: int, after: Mapping[Kind, Ducking]) -> set[Kind]:
    return {kind for kind, sound in sounds.items() if _due(sound, size) and _silenced(mix, kind, mix.levels, after)}


def _waiting(mix: Mix) -> set[Kind]:
    return {kind for kind in mix.sounds if _pausing(mix, kind) is Pausing.WAITS}


def _behind(mix: Mix, size: int) -> set[Kind]:
    if not mix.aside:
        return set()
    return {kind for kind, sound in mix.sounds.items() if _flows(mix, kind, Flow.IN_TURN) and not _due(sound, size)}


def _held_back(mix: Mix, paused: set[Kind], size: int) -> set[Kind]:
    if any(_flows(mix, kind, Flow.IN_TURN) for kind in paused):
        return paused | {kind for kind in mix.sounds if _flows(mix, kind, Flow.IN_TURN)}
    return paused | _behind(mix, size)


def _audible(mix: Mix, sounds: Mapping[Kind, Sound]) -> Mapping[Kind, Sound]:
    return {kind: sound for kind, sound in sounds.items() if _pausing(mix, kind) is not Pausing.GOES_ON_UNHEARD}


def pull(mix: Mix, size: int) -> tuple[bytes, Mix]:
    waiting = _waiting(mix)
    playing = {
        kind: sound
        for kind, sound in mix.sounds.items()
        if not _waits(mix, kind, sound, size) and kind not in waiting and kind not in mix.aside
    }
    levels = _moved(mix, _sounding(_audible(mix, playing), size), size)
    moved = replace(mix, levels=levels)
    if queued(mix) < size:
        return b"", moved
    paused = _held_back(mix, _paused(mix, playing, size, levels) | waiting, size)
    heard = {kind: sound for kind, sound in playing.items() if kind not in paused}
    if not heard:
        return b"", moved
    windows = [
        _ramped(_window(sound, size), _gained(mix, mix.levels, kind), _gained(mix, levels, kind))
        for kind, sound in _audible(mix, heard).items()
    ]
    return _summed(windows), replace(
        moved, sounds={**mix.sounds, **{kind: _after(sound, size) for kind, sound in heard.items()}}
    )


def retuned(mix: Mix, *, channels: Mapping[Kind, Channel], ducking: DuckingRules, held: int) -> Mix:
    return replace(
        mix,
        channels=channels,
        levels={kind: replace(each, rules=_rules_of(channels[kind], ducking)) for kind, each in mix.levels.items()},
        held=held,
        offsets={kind: bounded(offset, channels[kind].trim) for kind, offset in mix.offsets.items()},
    )


def trimmed(mix: Mix, kind: Kind, direction: Direction) -> Mix | AtLimit:
    moved = stepped(mix.offsets[kind], direction, mix.channels[kind].trim)
    if isinstance(moved, AtLimit):
        return moved
    return replace(mix, offsets={**mix.offsets, kind: moved})


def _turn_waits(mix: Mix, kind: Kind, sound: Sound) -> bool:
    waits = _pausing(mix, kind) is Pausing.WAITS or kind in mix.aside
    return waits or (not sound.start and not _level(mix.levels, kind))


def turn_paused(mix: Mix) -> bool:
    return any(
        _flows(mix, kind, Flow.IN_TURN) and sound.left and _turn_waits(mix, kind, sound)
        for kind, sound in mix.sounds.items()
    )


def _silencing(mix: Mix, kind: Kind) -> bool:
    return not _level(mix.levels, kind) or _pausing(mix, kind) is Pausing.WAITS


def hushed(mix: Mix) -> frozenset[Kind]:
    return frozenset(kind for kind in mix.channels if _flows(mix, kind, Flow.LIVE) and _silencing(mix, kind))
