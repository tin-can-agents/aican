from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from aican_audio.filtering import Filtering, filtering

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

INTEGRATED: Final = "lavfi.r128.I"
GATE: Final = -70.0


@dataclass(slots=True, kw_only=True)
class Loudness:
    measuring: Filtering
    integrated: float | None = None

    def _read(self, told: Iterable[Mapping[str, str]]) -> None:
        measures = [each[INTEGRATED] for each in told if INTEGRATED in each]
        if measures:
            measured = float(measures[-1])
            self.integrated = measured if measured > GATE else None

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
