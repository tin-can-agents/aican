from contextlib import AsyncExitStack, nullcontext

import pytest
from aican_encoder.ports import Scores
from aican_kernel.bus import Bus

from aican.configuration.language import language_pack
from aican.configuration.settings import Settings
from aican.entrypoints.lifecycle import switched
from aican.entrypoints.understanding.routing import (
    FollowingStops,
    entered_understanding,
    interpreting,
    rebuilt_understanding,
    route_finder,
    routes_of,
)
from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
from aican.features.understanding.abilities.understand.implementation.understand import Understanding
from tests.entrypoints.conftest import DRAINING, Agent, Raised, SettingsOf, Understood

pytestmark = pytest.mark.anyio

ENGLISH = language_pack("en")
ROUTES = tuple(route.name for route in ENGLISH.acknowledgements)
SCORES = Understood(ROUTES)
FAKE = {"adapter": "fake"}


def always_written() -> bool:
    return True


def understanding_of(settings: Settings) -> Understanding:
    return Understanding(scores=SCORES, routes=routes_of(settings, ENGLISH), written=always_written)


async def test_the_encoder_of_the_settings_understands_the_examples_of_the_language(settings_of: SettingsOf) -> None:
    example = ENGLISH.acknowledgements[0].examples[0]
    async with AsyncExitStack() as adapters:
        _, understanding = await entered_understanding(
            adapters, settings_of(understanding=FAKE), ENGLISH, Bus(buffer=8), always_written
        )
        assert route_finder(understanding)(example) == ROUTES[0]


def test_a_route_without_a_threshold_takes_the_one_of_the_settings(settings_of: SettingsOf) -> None:
    routes = routes_of(settings_of(understanding={"threshold": 0.42}), ENGLISH)
    assert {route.name: route.threshold for route in routes} == {
        route.name: 0.42 if route.threshold is None else route.threshold for route in ENGLISH.acknowledgements
    }


def test_the_ending_route_asks_the_words_of_the_settings_and_the_others_none(settings_of: SettingsOf) -> None:
    routes = routes_of(settings_of(understanding={"end_least_words": 3}), ENGLISH)
    assert {route.name: route.least_words for route in routes} == {
        route.name: 3 if route.ends else 0 for route in ENGLISH.acknowledgements
    }


def test_a_goodbye_of_too_few_words_is_interpreted_as_words_of_no_route(settings_of: SettingsOf) -> None:
    understood = interpreting(understanding_of(settings_of(understanding={"end_least_words": 2})))("end")
    assert (understood.route, understood.fallback is not None) == (None, True)


def test_a_goodbye_of_enough_words_takes_the_end_route(settings_of: SettingsOf) -> None:
    assert route_finder(understanding_of(settings_of(understanding={"end_least_words": 1})))("end") == "end"


def test_the_ending_route_asks_the_confidence_of_the_settings_and_the_others_none(settings_of: SettingsOf) -> None:
    routes = routes_of(settings_of(understanding={"end_least_confidence": -0.6}), ENGLISH)
    assert {route.name: route.least_confidence for route in routes} == {
        route.name: -0.6 if route.ends else None for route in ENGLISH.acknowledgements
    }


SURE_GOODBYES = {"end_least_words": 1, "end_least_confidence": -0.8}


def heard_with(confidence: float, settings: Settings) -> Understanding:
    understanding = understanding_of(settings)
    _ = understanding.heard("end", confidence)
    return understanding


def test_a_goodbye_heard_with_too_little_confidence_is_interpreted_as_words_of_no_route(
    settings_of: SettingsOf,
) -> None:
    understood = interpreting(heard_with(-1.03, settings_of(understanding=SURE_GOODBYES)))("end")
    assert (understood.route, understood.fallback is not None) == (None, True)


def test_a_goodbye_heard_with_enough_confidence_takes_the_end_route(settings_of: SettingsOf) -> None:
    assert route_finder(heard_with(-0.5, settings_of(understanding=SURE_GOODBYES)))("end") == "end"


def test_words_of_no_route_have_none(settings_of: SettingsOf) -> None:
    assert route_finder(understanding_of(settings_of()))("gibberish") is None


@pytest.mark.parametrize(("words", "route", "fallen_back"), [("stop", "stop", False), ("gibberish", None, True)])
def test_words_are_interpreted_by_their_route_or_else_by_their_form(
    settings_of: SettingsOf, words: str, route: str | None, *, fallen_back: bool
) -> None:
    understood = interpreting(understanding_of(settings_of()))(words)
    assert (understood.route, understood.fallback is not None) == (route, fallen_back)


async def prompted(settings: Settings, text: str) -> tuple[bool, list[str]]:
    agent, flag = Agent(), Raised()
    assistant = FollowingStops(assistant=agent, understanding=understanding_of(settings), flag=flag)
    await assistant.prompt(Prompt(text=text, interrupted=False, notes=()))
    await assistant.tell("news")
    await assistant.cancel()
    await assistant.close()
    await assistant.end()
    return flag.up, agent.asked


@pytest.mark.parametrize(("text", "refused"), [("stop", True), ("question", False)])
async def test_the_agent_is_asked_everything_and_its_tools_are_refused_after_a_stop(
    settings_of: SettingsOf, text: str, *, refused: bool
) -> None:
    assert await prompted(settings_of(), text) == (refused, [text, "told news", "cancelled", "closed", "ended"])


async def reloaded(running: Settings, loaded: Settings) -> tuple[Settings, bool]:
    async with switched(nullcontext[Scores](SCORES), DRAINING) as switch:
        taken = await rebuilt_understanding(switch, ENGLISH, running, loaded, Bus(buffer=8))
        return taken, switch.current is SCORES


async def test_the_encoder_is_left_alone_when_its_adapter_did_not_change(settings_of: SettingsOf) -> None:
    loaded = settings_of(understanding={"threshold": 0.4})
    assert await reloaded(settings_of(), loaded) == (loaded, True)


async def test_the_encoder_is_rebuilt_when_its_adapter_changed(settings_of: SettingsOf) -> None:
    loaded = settings_of(understanding=FAKE)
    assert await reloaded(settings_of(), loaded) == (loaded, False)


async def test_an_encoder_that_cannot_start_leaves_the_running_one(settings_of: SettingsOf) -> None:
    running = settings_of()
    assert await reloaded(running, settings_of(understanding={"adapter": "no-such-encoder"})) == (running, True)
