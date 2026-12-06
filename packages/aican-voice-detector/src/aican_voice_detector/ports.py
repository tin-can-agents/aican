from typing import Protocol, runtime_checkable

from aican_kernel.adapter import Adapter


class VoiceDetector(Protocol):
    @property
    def threshold(self) -> float: ...
    def probability(self, pcm: bytes, rate: int, /) -> float: ...


@runtime_checkable
class VoiceDetectorAdapter(Adapter[VoiceDetector], Protocol):
    pass
