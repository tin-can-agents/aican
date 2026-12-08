import logging
from typing import TYPE_CHECKING, Final

from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem

from aican_speech_openai.domain.readiness import UNKNOWN, Readiness, changes

if TYPE_CHECKING:
    from aican_kernel.adapter import Publish

logger = logging.getLogger(__name__)

NOT_STARTED: Final = "the local speech server could not be started"


class Announcer:
    def __init__(self, brick: str, publish: Publish) -> None:
        self._brick: str = brick
        self._publish: Publish = publish
        self._ready: Readiness = UNKNOWN

    async def succeeded(self) -> None:
        if changes(self._ready, ready=True):
            self._ready = True
            await self._publish(Ready(brick=self._brick))

    async def failed(self, message: str, detail: str) -> None:
        if changes(self._ready, ready=False):
            self._ready = False
            problem = Problem(category=Category.RECOVERING, message=message, detail=detail)
            await self._publish(Failed(brick=self._brick, problem=problem))

    async def not_started(self, reason: str) -> None:
        logger.warning("%s: %s", NOT_STARTED, reason)
        problem = Problem(category=Category.COULD_NOT_START, message=NOT_STARTED, detail=reason)
        await self._publish(Failed(brick=self._brick, problem=problem))
