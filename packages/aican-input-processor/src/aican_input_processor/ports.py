from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from aican_kernel.adapter import Adapter


@dataclass(frozen=True, slots=True, kw_only=True)
class Estimate:
    delay: float
    strength: float


class DelayEstimator(Protocol):
    def __call__(self, heard: bytes, played: bytes, /) -> Estimate | None: ...


class InputProcessor(Protocol):
    @property
    def lead(self) -> float: ...
    @property
    def estimator(self) -> DelayEstimator | None: ...
    def __call__(self, heard: bytes, reference: bytes, /) -> bytes: ...


@runtime_checkable
class InputProcessorAdapter(Adapter[InputProcessor | None], Protocol):
    pass
