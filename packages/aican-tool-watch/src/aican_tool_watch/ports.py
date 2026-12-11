from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from anyio.abc import TaskStatus

    from aican_tool_watch.tools import Tool


class Watching(Protocol):
    def appeared(self, alias: str, name: str, /, *, declared: bool) -> None: ...
    def left(self, name: str, /) -> None: ...
    def played(self, name: str, /, *, active: bool, fresh: bool) -> None: ...


class ToolWatch(Protocol):
    async def serve(self, tools: tuple[Tool, ...], watching: Watching, /, *, task_status: TaskStatus[None]) -> None: ...


@runtime_checkable
class ToolWatchAdapter(Adapter[ToolWatch], Protocol):
    def watches(self, tool: Tool, /) -> bool: ...
