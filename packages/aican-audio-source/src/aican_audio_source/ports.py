from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from aican_kernel.adapter import Section

    from aican_audio_source.audio import Audio, AudioRefused


class AudioSource(Protocol):
    def find(self, asked: str, /) -> Audio | AudioRefused: ...
    def pick(self) -> Audio | AudioRefused: ...


@runtime_checkable
class AudioSourceAdapter(Adapter[AudioSource | None], Protocol):
    def location(self, section: Section, /) -> str: ...
