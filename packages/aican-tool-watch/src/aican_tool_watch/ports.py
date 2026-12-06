from typing import TYPE_CHECKING, Protocol, runtime_checkable

import anyio
from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from anyio.abc import TaskStatus


class Activity(Protocol):
    @property
    def interface(self) -> str: ...
    @property
    def member(self) -> str: ...


class Read(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def path(self) -> str: ...
    @property
    def activity(self) -> Activity: ...
    @property
    def fresh(self) -> bool: ...


class Watching(Protocol):
    def destinations(self) -> tuple[str, ...]: ...
    def activities(self) -> tuple[Activity, ...]: ...
    def watches(self, name: str, /) -> bool: ...
    def owner_changed(self, name: str, owner: str, /, *, fresh: bool) -> tuple[Read, ...]: ...
    def status_read(self, name: str, status: str, /, *, fresh: bool) -> None: ...
    def status_changed(self, owner: str, path: str, interface: str, status: str, /) -> None: ...


class ToolWatch(Protocol):
    async def serve(
        self, watching: Watching, /, *, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED
    ) -> None: ...


@runtime_checkable
class ToolWatchAdapter(Adapter[ToolWatch], Protocol):
    pass
