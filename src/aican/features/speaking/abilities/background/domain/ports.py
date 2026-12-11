from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from aican.features.speaking.domain.audio import AudioRefused


class Track(Protocol):
    @property
    def key(self) -> str: ...
    @property
    def label(self) -> str: ...
    @property
    def live(self) -> bool: ...


class Ended(Protocol):
    @property
    def heard(self) -> bool: ...
    @property
    def reason(self) -> str | None: ...


class Source[T](Protocol):
    async def tracks(self) -> tuple[T, ...] | AudioRefused: ...


class Player[T](Protocol):
    async def play(self, track: T, /, *, rising: bool, resumed: bool) -> Ended: ...
    async def pause(self) -> None: ...
    async def resume(self) -> None: ...
