from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from aican_player.track import Ended, Fades, Track


class Output(Protocol):
    def play(self, pcm: bytes, /) -> None: ...
    def stop(self) -> None: ...
    def queued(self) -> int: ...
    def treated[U](self, frames: Iterator[bytes | U], /) -> Iterator[bytes | U]: ...


class Player(Protocol):
    async def play(self, track: Track, /, *, rising: bool, resumed: bool) -> Ended: ...
    async def pause(self) -> None: ...
    async def resume(self) -> None: ...


@runtime_checkable
class Players(Protocol):
    def player(self, output: Output, fades: Callable[[], Fades], /) -> Player: ...


@runtime_checkable
class PlayerAdapter(Adapter[Players], Protocol):
    pass
