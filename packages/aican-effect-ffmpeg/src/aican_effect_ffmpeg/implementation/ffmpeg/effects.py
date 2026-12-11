from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_audio.filtering import Filtering, filtering

from aican_effect_ffmpeg.domain.chain import filters_of, rendered

if TYPE_CHECKING:
    from aican_effect_ffmpeg.domain.chain import Link


@dataclass(frozen=True, slots=True, kw_only=True)
class Unchanged:
    def push(self, pcm: bytes, /) -> bytes:
        return pcm

    def end(self) -> bytes:
        return b""


@dataclass(frozen=True, slots=True, kw_only=True)
class FfmpegEffects:
    chain: tuple[Link, ...]
    rate: int

    @property
    def fingerprint(self) -> str:
        return rendered(filters_of(self.chain))

    def started(self) -> Filtering | Unchanged:
        filters = filters_of(self.chain)
        return filtering(filters, rate=self.rate, sample_format="s16") if filters else Unchanged()

    def whole(self, pcm: bytes, /) -> bytes:
        effect = self.started()
        return effect.push(pcm) + effect.end()
