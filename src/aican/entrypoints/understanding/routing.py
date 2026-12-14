import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican.configuration.reload import kept
from aican.entrypoints.adapters import tables_changed
from aican.entrypoints.lifecycle import Switched, draining_of, switched
from aican.entrypoints.understanding.understanding import Scoring, opened_scores
from aican.features.conversation.domain.turn_trace import Understood
from aican.features.speaking.abilities.acknowledge.domain.kinds import fallback
from aican.features.understanding.abilities.understand.implementation.understand import Understanding, follow
from aican.features.understanding.domain.meaning import Route

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractAsyncContextManager, AsyncExitStack

    from aican_encoder.ports import Scores
    from aican_kernel.bus import Bus

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import Settings
    from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
    from aican.features.conversation.abilities.hold_conversation.domain.ports import Assistant, Interpreter
    from aican.features.understanding.abilities.understand.domain.ports import Flag

logger = logging.getLogger(__name__)


def routes_of(settings: Settings, language: LanguagePack) -> tuple[Route, ...]:
    return tuple(
        Route(
            name=route.name,
            threshold=settings.understanding.threshold if route.threshold is None else route.threshold,
            least_words=settings.understanding.end_least_words if route.ends else 0,
            least_confidence=settings.understanding.end_least_confidence if route.ends else None,
            stops=route.stops,
            answers=route.answers,
        )
        for route in language.acknowledgements
    )


def _examples(language: LanguagePack) -> tuple[tuple[str, ...], ...]:
    return tuple(tuple(route.examples) for route in language.acknowledgements)


def _scores_opened(settings: Settings, language: LanguagePack, bus: Bus) -> AbstractAsyncContextManager[Scores]:
    return opened_scores(settings.understanding, _examples(language), bus.publish)


async def entered_understanding(
    adapters: AsyncExitStack, settings: Settings, language: LanguagePack, bus: Bus, written: Callable[[], bool]
) -> tuple[Switched[Scores], Understanding]:
    scores = await adapters.enter_async_context(
        switched(_scores_opened(settings, language, bus), draining_of(settings, "understanding"))
    )
    examples = _examples(language)
    logger.info("%d routes understood from %d examples", len(examples), sum(len(each) for each in examples))
    return scores, Understanding(scores=Scoring(switch=scores), routes=routes_of(settings, language), written=written)


def interpreting(understanding: Understanding) -> Interpreter:
    def interpret(words: str) -> Understood:
        meaning = understanding(words)
        if meaning.route is None:
            return Understood(route=None, ranking=meaning.ranking, fallback=fallback(words))
        return Understood(route=understanding.routes[meaning.route].name, ranking=meaning.ranking, fallback=None)

    return interpret


@dataclass(frozen=True, slots=True, kw_only=True)
class FollowingStops:
    assistant: Assistant
    understanding: Understanding
    flag: Flag

    async def prompt(self, prompt: Prompt) -> None:
        follow(self.flag, self.understanding(prompt.text))
        await self.assistant.prompt(prompt)

    async def tell(self, text: str) -> None:
        await self.assistant.tell(text)

    async def cancel(self) -> None:
        await self.assistant.cancel()

    async def close(self) -> None:
        await self.assistant.close()

    async def end(self) -> None:
        await self.assistant.end()


def route_finder(understanding: Understanding) -> Callable[[str], str | None]:
    def route_of(words: str) -> str | None:
        route = understanding(words).route
        return None if route is None else understanding.routes[route].name

    return route_of


async def rebuilt_understanding(
    scores: Switched[Scores], language: LanguagePack, running: Settings, settings: Settings, bus: Bus
) -> Settings:
    if not tables_changed(running.understanding, settings.understanding):
        return settings
    try:
        await scores.switch(_scores_opened(settings, language, bus))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the encoder is kept, the new one could not start: %s", error)
        return kept(settings, running, "understanding")
    logger.info("encoder rebuilt: %s", settings.understanding.adapter)
    return settings
