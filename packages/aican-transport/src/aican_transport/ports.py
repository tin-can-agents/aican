from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_transport.capabilities import Capabilities
    from aican_transport.received import Received


class Outgoing(Protocol):
    def __call__(self, size: int, due: float, /) -> bytes: ...


class Transport(Protocol):
    @property
    def capabilities(self) -> Capabilities: ...
    def carry(self, outgoing: Outgoing, /) -> AsyncGenerator[Received]: ...
    def discard(self) -> None: ...
    async def write(self, text: str, /) -> bool: ...


@runtime_checkable
class TransportAdapter(Adapter[Transport], Protocol):
    pass
