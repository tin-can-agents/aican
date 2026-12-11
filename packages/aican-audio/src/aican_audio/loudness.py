from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_audio.domain.loudness import integrated_of
from aican_audio.filtering import Filtering, filtering

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping


@dataclass(slots=True, kw_only=True)
class Loudness:
    measuring: Filtering
    integrated: float | None = None

    def _read(self, told: Iterable[Mapping[str, str]]) -> None:
        self.integrated = integrated_of(told, self.integrated)

    def hear(self, pcm: bytes, /) -> None:
        self._read(self.measuring.read(pcm))

    def end(self) -> None:
        self._read(self.measuring.read_end())


def loudness(*, rate: int) -> Loudness:
    return Loudness(measuring=filtering((("ebur128", "metadata=1:framelog=quiet"),), rate=rate, sample_format="s16"))


def loudness_of(pcm: bytes, *, rate: int) -> float | None:
    measured = loudness(rate=rate)
    measured.hear(pcm)
    measured.end()
    return measured.integrated
