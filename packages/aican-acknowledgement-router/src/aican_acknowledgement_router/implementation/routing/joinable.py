import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_acknowledgement_router.implementation.routing.router import Router

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Mapping, Sequence

    from aican_acknowledgement.ports import Acknowledgement, Bridge

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class JoinableRouter:
    draw: Callable[[Sequence[str]], str]
    sentences: Mapping[str, Sequence[str]]

    @asynccontextmanager
    async def joined(self, bridge: Bridge, /) -> AsyncGenerator[Acknowledgement]:
        router = Router(draw=self.draw, sentences=self.sentences)
        async with bridge.voices.following(router.prepare):
            logger.info("the router says the acknowledgements")
            yield router
