from typing import TYPE_CHECKING

from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem

if TYPE_CHECKING:
    from aican_kernel.adapter import Publish


class Readiness:
    def __init__(self, brick: str, publish: Publish) -> None:
        self._brick: str = brick
        self._publish: Publish = publish
        self._ready: bool | None = None

    async def succeeded(self) -> None:
        if self._ready is not True:
            self._ready = True
            await self._publish(Ready(brick=self._brick))

    async def failed(self, message: str, detail: str) -> None:
        if self._ready is not False:
            self._ready = False
            problem = Problem(category=Category.RECOVERING, message=message, detail=detail)
            await self._publish(Failed(brick=self._brick, problem=problem))
