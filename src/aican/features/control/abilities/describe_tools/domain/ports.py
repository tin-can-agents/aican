from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from aican.features.control.domain.sheet import Attempt
    from aican.features.control.domain.tool import Tool


class CommandSource(Protocol):
    async def commands(self, tool: Tool, /) -> Attempt: ...
