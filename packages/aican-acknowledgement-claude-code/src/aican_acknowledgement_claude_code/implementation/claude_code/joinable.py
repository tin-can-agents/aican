import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import anyio

from aican_acknowledgement_claude_code.domain.session import environment_of
from aican_acknowledgement_claude_code.implementation.claude_code.phrased import Phrased
from aican_acknowledgement_claude_code.implementation.claude_code.sessions import claude_code

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_acknowledgement.ports import Acknowledgement, Bridge, Clip, Request

    from aican_acknowledgement_claude_code.domain.session import ClaudeCodeSetup

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _Unwritten:
    fallback: Acknowledgement | None

    def anticipate(self, _request: Request, /) -> None:
        pass

    def said(self, sentence: str, /) -> None:
        if self.fallback is not None:
            self.fallback.said(sentence)

    async def __call__(self, request: Request, /) -> Clip | None:
        return None if self.fallback is None else await self.fallback(request)


@dataclass(frozen=True, slots=True, kw_only=True)
class JoinableClaudeCode:
    setup: ClaudeCodeSetup | None
    routed: frozenset[str]
    wait: float
    clock: Callable[[], float]

    @asynccontextmanager
    async def joined(self, bridge: Bridge, /) -> AsyncGenerator[Acknowledgement]:
        setup = self.setup
        if setup is None or bridge.review is None:
            logger.warning("the language has no wording to write acknowledgements: the fallback says them")
            yield _Unwritten(bridge.fallback)
            return
        environment = environment_of(os.environ)
        async with claude_code(setup, environment) as phrase, anyio.create_task_group() as tasks:
            phrased = Phrased(
                phrase=phrase,
                voice=bridge.voices.whole,
                review=bridge.review,
                routed=self.routed,
                wait=self.wait,
                clock=self.clock,
                tasks=tasks,
                tell=bridge.tell,
                fallback=bridge.fallback,
            )
            logger.info("%s through Claude Code writes the acknowledgements", setup.model)
            try:
                yield phrased
            finally:
                phrased.closed = True
                tasks.cancel_scope.cancel()
