from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from anyio.abc import TaskStatus

    from aican_local_control.choices import TransportChoice


class Refused(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def reason(self) -> str: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Unreached:
    reason: str


class Orders(Protocol):
    def cut(self) -> None: ...
    def pause(self) -> None: ...
    def resume(self) -> None: ...
    def notify(self, sentence: str, kind: str, /) -> Refused | None: ...
    async def choose_transport(self, name: str, /) -> TransportChoice: ...


class LocalControl(Protocol):
    async def serve(self, orders: Orders, /, *, task_status: TaskStatus[None]) -> None: ...
    async def pause_listening(self) -> Unreached | None: ...
    async def resume_listening(self) -> Unreached | None: ...
    async def choose_transport(self, name: str, /) -> TransportChoice | Unreached: ...


@runtime_checkable
class LocalControlAdapter(Adapter[LocalControl], Protocol):
    pass
