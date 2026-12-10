from dataclasses import dataclass, replace
from typing import Final

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from aican.features.control.abilities.recognize_orders.domain.channel_orders import (
    aimed_on_channel,
    remembered_on_channel,
)
from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Command,
    Intent,
    OnChannel,
    Recognition,
    ToolCommands,
    recognized,
)
from aican.features.control.abilities.recognize_orders.domain.unnamed_orders import Aimed, Unaimed
from aican.features.control.domain.action import DbusMethod
from aican.features.control.domain.running import Running

scenarios("channel_orders.feature")

PLAYER: Final = "org.mpris.MediaPlayer2.Player"
NAMES: Final = {
    "radio": "org.mpris.MediaPlayer2.radio",
    "podcasts": "org.mpris.MediaPlayer2.podcasts",
    "clock": "org.mpris.MediaPlayer2.clock",
}
CHANNELS: Final = {"programs": frozenset({"radio", "podcasts"}), "alarm": frozenset({"clock"})}
WORDS: Final = {"music": "programs", "alarm": "alarm", "notifications": "notification"}
INTENTS: Final = {
    "pauses": "HassMediaPause",
    "paused": "HassMediaPause",
    "stops": "stop",
    "resumes": "HassMediaUnpause",
    "skips": "HassMediaNext",
}
MEMBERS: Final = {"paused": "Pause", "stopped": "Stop", "resumed": "Play", "skip to the next": "Next"}


def commands(alias: str) -> tuple[Command, ...]:
    return tuple(
        Command(
            name=f"{PLAYER}.{member}",
            title=member,
            action=DbusMethod(
                destination=NAMES[alias], path="/", interface=PLAYER, member=member, signature="", returns=""
            ),
        )
        for member in MEMBERS.values()
    )


TOOLS: Final = tuple(
    ToolCommands(alias=alias, commands=commands(alias), declared_direct=frozenset(), removed_direct=frozenset())
    for alias in NAMES
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Scene:
    running: tuple[Running, ...]
    paused: frozenset[str]
    aimed: Aimed | Unaimed | None


def playing(*aliases: str) -> Scene:
    return Scene(
        running=tuple(Running(alias=alias, name=NAMES[alias], active=alias in aliases, rank=None) for alias in NAMES),
        paused=frozenset(),
        aimed=None,
    )


def destinations(aimed: Aimed | Unaimed) -> frozenset[str]:
    orders = aimed.orders if isinstance(aimed, Aimed) else ()
    return frozenset(each.call.action.destination for each in orders)


def order(scene: Scene, intent: str, word: str) -> Scene:
    on = OnChannel(intent=INTENTS[intent], channel=WORDS[word], slots=())
    aimed = aimed_on_channel(on, scene.running, scene.paused, TOOLS, CHANNELS)
    done = destinations(aimed)
    stopped = tuple(replace(each, active=each.active and each.name not in done) for each in scene.running)
    return Scene(running=stopped, paused=remembered_on_channel(on, scene.paused, done), aimed=aimed)


def reached(scene: Scene) -> list[tuple[str, str]]:
    aimed = scene.aimed
    orders = aimed.orders if isinstance(aimed, Aimed) else ()
    return sorted((each.alias, each.call.action.member) for each in orders if isinstance(each.call.action, DbusMethod))


@pytest.fixture
def scene() -> Scene:
    return playing()


@given("the radio, the podcasts and the clock play", target_fixture="scene")
def everything_plays() -> Scene:
    return playing("radio", "podcasts", "clock")


@given("the radio and the clock play", target_fixture="scene")
def radio_and_clock_play() -> Scene:
    return playing("radio", "clock")


@given("the clock plays", target_fixture="scene")
def clock_plays() -> Scene:
    return playing("clock")


@given("the radio plays", target_fixture="scene")
def radio_plays() -> Scene:
    return playing("radio")


@given("the radio started, then the podcasts, then the clock", target_fixture="scene")
def started_in_turn() -> Scene:
    ranks = {"radio": 1, "podcasts": 2, "clock": 3}
    return replace(
        playing(), running=tuple(Running(alias=a, name=NAMES[a], active=True, rank=r) for a, r in ranks.items())
    )


@given("the speaker paused the music and the alarm", target_fixture="scene")
def paused_both(scene: Scene) -> Scene:
    return order(order(scene, "paused", "music"), "paused", "alarm")


@when(parsers.parse("the speaker {intent} the {word}"), target_fixture="scene")
def the_speaker_orders(scene: Scene, intent: str, word: str) -> Scene:
    return order(scene, intent, word)


@then(parsers.parse("the radio and the podcasts are {done}"))
def radio_and_podcasts(scene: Scene, done: str) -> None:
    assert reached(scene) == [("podcasts", MEMBERS[done]), ("radio", MEMBERS[done])]


@then(parsers.parse("only the {alias} is {done}"))
def only(scene: Scene, alias: str, done: str) -> None:
    assert reached(scene) == [(alias, MEMBERS[done])]


@then(parsers.parse("only the {alias} skip to the next"))
def only_next(scene: Scene, alias: str) -> None:
    assert reached(scene) == [(alias, "Next")]


def reason_of(scene: Scene) -> str | None:
    return scene.aimed.reason if isinstance(scene.aimed, Unaimed) else None


@then(parsers.parse("the order reaches no tool, because {reason}"))
def no_tool(scene: Scene, reason: str) -> None:
    assert reason_of(scene) == reason


LEVELS = {"louder": "speak_louder", "softer": "speak_softer"}
SAID = {"speak_louder": "speak louder", "speak_softer": "speak softer"}


def heard(intent: str, tools: tuple[ToolCommands, ...]) -> Recognition:
    return recognized(SAID[intent], Intent(name=intent, tool=None, channel=None, slots=()), tools)


@pytest.fixture
def declared() -> tuple[ToolCommands, ...]:
    return TOOLS


@given("no tool is declared", target_fixture="declared")
def nothing_declared() -> tuple[ToolCommands, ...]:
    return ()


@when(parsers.parse("the bridge is asked to speak {level}"), target_fixture="recognition")
def asks_to_speak(declared: tuple[ToolCommands, ...], level: str) -> Recognition:
    return heard(LEVELS[level], declared)


@then(parsers.parse("the order makes the voice's channel {level}"))
def voice_channel(recognition: Recognition, level: str) -> None:
    assert recognition == OnChannel(intent=LEVELS[level], channel="voice", slots=())
