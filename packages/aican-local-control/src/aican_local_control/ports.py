from typing import TYPE_CHECKING, Protocol, runtime_checkable

import anyio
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


class LocalControl(Protocol):
    async def serve(self, orders: Orders, /, *, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED) -> None: ...


@runtime_checkable
class LocalControlAdapter(Adapter[LocalControl], Protocol):
    pass
