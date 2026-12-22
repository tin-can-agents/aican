import time
from collections.abc import Callable
from functools import cache

import anyio
import pytest
from aican_encoder.discovery import encoder_adapter
from aican_encoder.ports import Encoder, EncoderAdapter, Scores
from aican_kernel.adapter import Context
from aican_kernel.bus import Bus
from pydantic import JsonValue

from aican.configuration.language import language_pack
from aican.configuration.sections import settings_schema
from aican.configuration.settings import Language, UnderstandingSettings
from aican.features.speaking.abilities.acknowledge.domain.kinds import fallback
from aican.features.understanding.abilities.understand.implementation.understand import Understanding
from aican.features.understanding.domain.meaning import Route


async def _opened() -> Encoder:
    adapter = encoder_adapter(UnderstandingSettings().adapter)
    assert isinstance(adapter, EncoderAdapter)
    context = Context(brick="understanding", clock=time.monotonic, publish=Bus(buffer=1).publish, section=dict)
    async with adapter.opened({}, context) as encoder:
        return encoder


@pytest.fixture(scope="session")
def encoder() -> Encoder:
    return anyio.run(_opened)


@pytest.fixture(scope="session")
def route_of(encoder: Encoder) -> Callable[[Language, str], str]:
    @cache
    def routing(language: Language) -> tuple[Scores, tuple[Route, ...]]:
        pack = language_pack(language)
        routes = tuple(
            Route(
                name=each.name,
                threshold=UnderstandingSettings().threshold if each.threshold is None else each.threshold,
                least_words=UnderstandingSettings().end_least_words if each.ends else 0,
                least_confidence=UnderstandingSettings().end_least_confidence if each.ends else None,
                stops=each.stops,
                answers=each.answers,
            )
            for each in pack.acknowledgements
        )
        scores = encoder.scorer([each.examples for each in pack.acknowledgements])
        return scores, routes

    def route(language: Language, words: str) -> str:
        scores, routes = routing(language)
        meaning = Understanding(scores=scores, routes=routes, written=lambda: True)(words)
        return fallback(words) if meaning.route is None else routes[meaning.route].name

    return route


@pytest.fixture(scope="session")
def schema() -> dict[str, JsonValue]:
    return settings_schema()
