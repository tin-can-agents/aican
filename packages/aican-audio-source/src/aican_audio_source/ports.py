from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from aican_kernel.adapter import Section

    from aican_audio_source.audio import AudioAmbiguous, AudioRefused, Tracks


class AudioSource(Protocol):
    def tracks(self) -> Tracks | AudioRefused: ...
    def find(self, asked: str, /) -> Tracks | AudioRefused | AudioAmbiguous: ...


@runtime_checkable
class AudioSourceAdapter(Adapter[AudioSource | None], Protocol):
    def location(self, section: Section, /) -> str: ...
