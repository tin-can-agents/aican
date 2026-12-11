from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from anyio.abc import TaskStatus


class Refused(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def reason(self) -> str: ...


class Orders(Protocol):
    def cut(self) -> None: ...
    def notify(self, sentence: str, kind: str, /) -> Refused | None: ...
    def resume(self) -> None: ...


class LocalControl(Protocol):
    async def serve(self, orders: Orders, /, *, task_status: TaskStatus[None]) -> None: ...


@runtime_checkable
class LocalControlAdapter(Adapter[LocalControl], Protocol):
    pass
