from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

from aican_audio.filtering import filtering
from aican_audio.loudness import Loudness, loudness, loudness_of

from aican_effect_ffmpeg.domain.chain import Loudness as Target
from aican_effect_ffmpeg.domain.chain import fingerprint_of, stages_of

if TYPE_CHECKING:
    from aican_effect_ffmpeg.domain.chain import Filter, Link, Stage


class Effect(Protocol):
    def push(self, pcm: bytes, /) -> bytes: ...
    def end(self) -> bytes: ...


class Effects(Protocol):
    def started(self) -> Effect: ...
    def whole(self, pcm: bytes, /) -> bytes: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Filters:
    filters: tuple[Filter, ...]
    rate: int

    def started(self) -> Effect:
        return filtering(self.filters, rate=self.rate, sample_format="s16")

    def whole(self, pcm: bytes, /) -> bytes:
        effect = self.started()
        return effect.push(pcm) + effect.end()


@dataclass(frozen=True, slots=True, kw_only=True)
class Levelling:
    target: Target
    rate: int
    heard: Loudness

    def started(self) -> Effect:
        if self.heard.integrated is None:
            return LevelledOnceWhole(levelling=self)
        return Levelled(levelling=self, gain=self.gained(self.heard.integrated).started())

    def gained(self, measured: float | None) -> Filters:
        return Filters(filters=(self.target.gain(measured),), rate=self.rate)

    def whole(self, pcm: bytes, /) -> bytes:
        return self.gained(loudness_of(pcm, rate=self.rate)).whole(pcm)


@dataclass(frozen=True, slots=True, kw_only=True)
class Levelled:
    levelling: Levelling
    gain: Effect

    def push(self, pcm: bytes, /) -> bytes:
        self.levelling.heard.hear(pcm)
        return self.gain.push(pcm)

    def end(self) -> bytes:
        return self.gain.end()


@dataclass(slots=True, kw_only=True)
class LevelledOnceWhole:
    levelling: Levelling
    held: bytes = b""

    def push(self, pcm: bytes, /) -> bytes:
        self.levelling.heard.hear(pcm)
        self.held += pcm
        return b""

    def end(self) -> bytes:
        return self.levelling.whole(self.held)


@dataclass(frozen=True, slots=True, kw_only=True)
class Chained:
    effects: tuple[Effect, ...]

    def push(self, pcm: bytes, /) -> bytes:
        for effect in self.effects:
            pcm = effect.push(pcm)
        return pcm

    def end(self) -> bytes:
        rest = b""
        for effect in self.effects:
            rest = effect.push(rest) + effect.end()
        return rest


@dataclass(frozen=True, slots=True, kw_only=True)
class FfmpegEffects:
    fingerprint: str
    stages: tuple[Effects, ...] = field(default=())

    def started(self) -> Effect:
        return Chained(effects=tuple(stage.started() for stage in self.stages))

    def whole(self, pcm: bytes, /) -> bytes:
        for stage in self.stages:
            pcm = stage.whole(pcm)
        return pcm


def _built(stage: Stage, rate: int) -> Effects:
    if isinstance(stage, Target):
        return Levelling(target=stage, rate=rate, heard=loudness(rate=rate))
    return Filters(filters=stage, rate=rate)


def ffmpeg_effects(chain: tuple[Link, ...], *, rate: int) -> FfmpegEffects:
    return FfmpegEffects(
        fingerprint=fingerprint_of(chain), stages=tuple(_built(stage, rate) for stage in stages_of(chain))
    )
