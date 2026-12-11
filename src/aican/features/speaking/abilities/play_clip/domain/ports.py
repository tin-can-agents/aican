from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from aican.features.speaking.domain.audio import Audio, AudioRefused


class Clips(Protocol):
    def find(self, asked: str, /) -> Audio | AudioRefused: ...
