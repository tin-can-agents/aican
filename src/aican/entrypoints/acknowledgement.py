import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, assert_never

import anyio

from aican.configuration.settings import ClaudeCodeAcknowledgementSettings, RouterAcknowledgementSettings
from aican.features.conversation.domain.turn_trace import AcknowledgementChosen
from aican.features.speaking.abilities.acknowledge.domain.phrase import PhraseOutcome, PhraseRules
from aican.features.speaking.abilities.acknowledge.implementation.acknowledge import Phrased
from aican.features.speaking.abilities.acknowledge.implementation.claude_code import (
    ClaudeCodeSetup,
    claude_code,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Mapping

    from aican.configuration.language import PhrasingWording
    from aican.configuration.settings import AcknowledgementSettings, ClaudeCodePhrasingSettings
    from aican.entrypoints.lifecycle import Switched
    from aican.features.conversation.domain.turn_trace import Report
    from aican.features.speaking.abilities.acknowledge.implementation.acknowledge import Clip, Clips, Voicing

logger = logging.getLogger(__name__)

GRACE: Final = 5.0


def claude_code_setup(settings: ClaudeCodePhrasingSettings, wording: PhrasingWording) -> ClaudeCodeSetup:
    return ClaudeCodeSetup(
        executable=settings.executable,
        model=settings.model,
        effort=settings.effort,
        prompt=wording.prompt,
        warm_up=wording.warm_up,
        turns=settings.turns,
        timeout=settings.timeout,
        retry=settings.retry,
        grace=GRACE,
    )


def chosen(outcome: PhraseOutcome, at: float) -> AcknowledgementChosen:
    return AcknowledgementChosen(
        words=outcome.words,
        sentence=outcome.sentence,
        source=outcome.source,
        reason=outcome.reason,
        phrasing=outcome.phrasing,
        voicing=outcome.voicing,
        waited=outcome.waited,
        at=at,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PhrasingWiring:
    voice: Voicing
    route_of: Callable[[str], str | None]
    telemetry: Callable[[Report], None]
    wording: PhrasingWording | None
    environment: Mapping[str, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Acknowledged:
    phrasing: Switched[Phrased | None]
    clips: Clips

    async def __call__(self, words: str) -> Clip | None:
        phrased = self.phrasing.current
        if phrased is None:
            return await self.clips(words)
        return await phrased.acknowledge(words, self.clips)


def anticipate(phrasing: Switched[Phrased | None], words: str) -> None:
    phrased = phrasing.current
    if phrased is not None:
        phrased.anticipate(words)


def _routed(wiring: PhrasingWiring, routes: tuple[str, ...]) -> Callable[[str], bool]:
    def routed(words: str) -> bool:
        return wiring.route_of(words) in routes

    return routed


def _told(wiring: PhrasingWiring) -> Callable[[PhraseOutcome], None]:
    def told(outcome: PhraseOutcome) -> None:
        wiring.telemetry(chosen(outcome, anyio.current_time()))

    return told


@asynccontextmanager
async def _phrased(
    settings: ClaudeCodeAcknowledgementSettings, wording: PhrasingWording, wiring: PhrasingWiring
) -> AsyncGenerator[Phrased]:
    setup = claude_code_setup(settings.claude_code, wording)
    async with claude_code(setup, wiring.environment) as phrase, anyio.create_task_group() as tasks:
        phrased = Phrased(
            phrase=phrase,
            voice=wiring.voice,
            rules=PhraseRules(forbidden=wording.forbidden),
            routed=_routed(wiring, settings.routed),
            wait=settings.wait,
            clock=anyio.current_time,
            tasks=tasks,
            told=_told(wiring),
        )
        logger.info("%s through Claude Code writes the acknowledgements", setup.model)
        try:
            yield phrased
        finally:
            phrased.closed = True
            tasks.cancel_scope.cancel()


@asynccontextmanager
async def _written(
    settings: ClaudeCodeAcknowledgementSettings, wiring: PhrasingWiring
) -> AsyncGenerator[Phrased | None]:
    if wiring.wording is None:
        logger.warning("the language has no wording to write acknowledgements: the router says them")
        yield None
        return
    async with _phrased(settings, wiring.wording, wiring) as phrased:
        yield phrased


@asynccontextmanager
async def phrasing(settings: AcknowledgementSettings, wiring: PhrasingWiring) -> AsyncGenerator[Phrased | None]:
    match settings:
        case RouterAcknowledgementSettings():
            logger.info("the router says the acknowledgements")
            yield None
        case ClaudeCodeAcknowledgementSettings():
            async with _written(settings, wiring) as phrased:
                yield phrased
        case _:
            assert_never(settings)
