from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from aican.features.speaking.abilities.mix.domain.channels import Kind
    from aican.features.speaking.abilities.mix.domain.played import Pause, Played


class Master(Protocol):
    def __call__(self, summed: bytes, size: int, /) -> bytes: ...


class Reference(Protocol):
    def __call__(self, played: Played, /) -> None: ...


class Pauses(Protocol):
    def __call__(self, pause: Pause, /) -> None: ...


class Hushes(Protocol):
    def __call__(self, hushed: frozenset[Kind], /) -> None: ...


class Output(Protocol):
    def play(self, pcm: bytes) -> None: ...
    def stop(self) -> None: ...
    def queued(self) -> int: ...
    def set_aside(self, *, aside: bool) -> None: ...
