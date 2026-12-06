from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from collections.abc import Mapping


class TurnDetector(Protocol):
    @property
    def short_pause(self) -> float | None: ...
    @property
    def unfinished_silence(self) -> float | None: ...
    @property
    def threshold(self) -> float | None: ...
    @property
    def attributes(self) -> Mapping[str, str | float | bool]: ...
    def probability(self, pcm: bytes, rate: int, /) -> float: ...


@runtime_checkable
class TurnDetectorAdapter(Adapter[TurnDetector], Protocol):
    pass
