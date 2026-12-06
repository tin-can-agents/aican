from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator


class Sound(Protocol):
    def heard(self) -> AsyncGenerator[bytes]: ...


class Speaker(Protocol):
    def play(self, pcm: bytes) -> None: ...
