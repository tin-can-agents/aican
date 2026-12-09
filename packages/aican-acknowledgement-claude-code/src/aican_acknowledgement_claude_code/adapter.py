import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio
from aican_acknowledgement.settings import HANDED
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_acknowledgement_claude_code.phrased import Phrased
from aican_acknowledgement_claude_code.sessions import ClaudeCodeSetup, claude_code, environment_of
from aican_acknowledgement_claude_code.settings import ClaudeCodeSettings, Wording

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_acknowledgement.ports import Acknowledgement, Bridge, Clip, Joinable, Request
    from aican_kernel.adapter import Context, Schema, Section

logger = logging.getLogger(__name__)

GRACE: Final = 5.0


def _own(section: Section) -> dict[str, object]:
    return {key: value for key, value in section.items() if key not in HANDED}


def claude_code_setup(settings: ClaudeCodeSettings, prompt: str, warm_up: str) -> ClaudeCodeSetup:
    return ClaudeCodeSetup(
        executable=settings.executable,
        model=settings.model,
        effort=settings.effort,
        prompt=prompt,
        warm_up=warm_up,
        turns=settings.turns,
        timeout=settings.timeout,
        warm_up_timeout=settings.warm_up_timeout,
        retry=settings.retry,
        grace=GRACE,
    )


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
class _Joinable:
    settings: ClaudeCodeSettings
    wording: Wording
    clock: Callable[[], float]

    @asynccontextmanager
    async def joined(self, bridge: Bridge, /) -> AsyncGenerator[Acknowledgement]:
        prompt, warm_up = self.wording.prompt, self.wording.warm_up
        if prompt is None or warm_up is None or bridge.review is None:
            logger.warning("the language has no wording to write acknowledgements: the fallback says them")
            yield _Unwritten(bridge.fallback)
            return
        setup = claude_code_setup(self.settings, prompt, warm_up)
        environment = environment_of(os.environ)
        async with claude_code(setup, environment) as phrase, anyio.create_task_group() as tasks:
            phrased = Phrased(
                phrase=phrase,
                voice=bridge.voices.whole,
                review=bridge.review,
                routed=frozenset(self.settings.routed),
                wait=self.settings.wait,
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


@dataclass(frozen=True, slots=True)
class ClaudeCodeAcknowledgementAdapter:
    @property
    def schema(self) -> Schema:
        return ClaudeCodeSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = ClaudeCodeSettings.model_validate(_own(section))
        except ValidationError as error:
            return [
                Problem(
                    category=Category.COULD_NOT_START,
                    message=detail["msg"],
                    detail=".".join(str(part) for part in detail["loc"]),
                )
                for detail in error.errors(include_url=False, include_input=False, include_context=False)
            ]
        return []

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Joinable]:
        yield _Joinable(
            settings=ClaudeCodeSettings.model_validate(_own(section)),
            wording=Wording.model_validate(dict(section)),
            clock=context.clock,
        )
