from dataclasses import dataclass
from typing import Final

import numpy as np

from aican_audio.filtering import FRAMES_PER_SECOND, Filtering, filtering
from aican_audio.pcm import FULL_SCALE, SAMPLE_BYTES

OVERSAMPLING: Final = 4
LOOKAHEAD: Final = 5
RELEASE: Final = 50
PER_SECOND: Final = 1000


def _filtering(ceiling: float, rate: int) -> Filtering:
    limit = 10 ** (ceiling / 20)
    return filtering(
        (
            ("aresample", str(rate * OVERSAMPLING)),
            ("alimiter", f"limit={limit}:attack={LOOKAHEAD}:release={RELEASE}:level=disabled"),
            ("aresample", str(rate)),
        ),
        rate=rate,
        sample_format="flt",
    )


@dataclass(slots=True, kw_only=True)
class Limiter:
    filtering: Filtering
    delayed: int
    held: bytes = b""
    owed: int = 0

    def __call__(self, summed: bytes, size: int, /) -> bytes:
        if not summed and self.owed <= 0:
            return b""
        self.owed = self.delayed if summed else self.owed - size
        samples = np.frombuffer(summed, dtype=np.float32) if summed else np.zeros(size // SAMPLE_BYTES, np.float32)
        ready = self.held + self.filtering.push((samples / np.float32(FULL_SCALE)).tobytes())
        self.held = ready[size:]
        return ready[:size]


def limiter(*, ceiling: float, rate: int) -> Limiter:
    limited = _filtering(ceiling, rate)
    warming = rate // FRAMES_PER_SECOND
    late = warming * SAMPLE_BYTES - len(limited.push(np.zeros(warming, dtype=np.float32).tobytes()))
    return Limiter(filtering=limited, delayed=rate * LOOKAHEAD // PER_SECOND * SAMPLE_BYTES + late)
