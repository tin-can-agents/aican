from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from aican.features.speaking.abilities.hold_music.domain.audio import Audio, AudioRefused


class Speaker(Protocol):
    def play(self, pcm: bytes) -> None: ...
    def stop(self) -> None: ...
    def queued(self) -> int: ...


class AudioSource(Protocol):
    def pick(self) -> Audio | AudioRefused: ...
