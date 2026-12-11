from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt
import soxr
from aican_input_processor.audio import RATE
from aican_input_processor.ports import Estimate
from pyroomacoustics import sync

ANALYSED: Final = 8000


@dataclass(frozen=True, slots=True, kw_only=True)
class PyroomacousticsDelay:
    rate: int

    def _signal(self, pcm: bytes) -> npt.NDArray[np.float32]:
        return soxr.resample(np.frombuffer(pcm, np.int16).astype(np.float32), self.rate, ANALYSED)

    def __call__(self, heard: bytes, played: bytes, /) -> Estimate | None:
        heard_signal = self._signal(heard)
        played_signal = self._signal(played)
        if not (heard_signal.any() and played_signal.any()):
            return None
        lags = sync.correlate(heard_signal, played_signal, phat=True)[len(heard_signal) - 1 : len(played_signal)]
        return Estimate(delay=int(lags.argmax()) / ANALYSED, strength=float(lags.max()))


def opened_estimator() -> PyroomacousticsDelay:
    return PyroomacousticsDelay(rate=RATE)
