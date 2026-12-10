from dataclasses import replace
from typing import Final

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Command,
    Intent,
    NotAnOrder,
    Order,
    Recognition,
    ToolCommands,
    recognized,
)
from aican.features.control.domain.action import DbusMethod, DbusProperty

scenarios("direct_orders.feature")

ROOT: Final = "org.mpris.MediaPlayer2"
PLAYER: Final = f"{ROOT}.Player"
RADIO: Final = "org.mpris.MediaPlayer2.radio"
PATH: Final = "/org/mpris/MediaPlayer2"


def method(interface: str, member: str, returns: str) -> Command:
    action = DbusMethod(destination=RADIO, path=PATH, interface=interface, member=member, signature="", returns=returns)
    return Command(name=f"{interface}.{member}", title=member, action=action)


VOLUME: Final = Command(
    name=f"{PLAYER}.Volume.Set",
    title="Volume",
    action=DbusProperty(
        destination=RADIO, path=PATH, interface=PLAYER, property="Volume", signature="d", operation="set"
    ),
)
COMMANDS: Final = (
    *(method(PLAYER, member, "") for member in ("Play", "Pause", "PlayPause", "Stop", "Next", "Previous")),
    VOLUME,
    method(ROOT, "Quit", ""),
    method(ROOT, "Raise", ""),
    method(PLAYER, "GetPosition", "x"),
)


def heard(name: str, tool: str | None, *slots: tuple[str, float]) -> Intent:
    return Intent(name=name, tool=tool, channel=None, slots=slots)


INTENTS: Final = {
    "pause the radio": heard("HassMediaPause", "radio"),
    "resume the radio": heard("HassMediaUnpause", "radio"),
    "stop the radio": heard("stop", "radio"),
    "next on the radio": heard("HassMediaNext", "radio"),
    "previous on the radio": heard("HassMediaPrevious", "radio"),
    "set the radio to 30 %": heard("HassSetVolume", "radio", ("volume_level", 30.0)),
    "quit the radio": heard("quit", "radio"),
    "pause": heard("HassMediaPause", None),
}


@pytest.fixture
def radio() -> ToolCommands:
    return ToolCommands(alias="radio", commands=COMMANDS, declared_direct=frozenset(), removed_direct=frozenset())


@given(parsers.parse("the configuration declares {command} of the radio direct"), target_fixture="radio")
def declared(radio: ToolCommands, command: str) -> ToolCommands:
    return replace(radio, declared_direct=frozenset({command}))


@given(parsers.parse("the configuration removes {command} of the radio from direct"), target_fixture="radio")
def removed(radio: ToolCommands, command: str) -> ToolCommands:
    return replace(radio, removed_direct=frozenset({command}))


@when(parsers.parse('the speaker says "{words}"'), target_fixture="recognition")
def says(radio: ToolCommands, words: str) -> Recognition:
    return recognized(words, INTENTS.get(words), (radio,))


def command_of(recognition: Recognition) -> str | None:
    return recognition.command if isinstance(recognition, Order) else None


@then(parsers.parse("the bridge runs {command} of the radio"))
def runs(recognition: Recognition, command: str) -> None:
    assert command_of(recognition) == command


@then("the words go to the assistant")
def to_the_assistant(recognition: Recognition) -> None:
    assert recognition == NotAnOrder()
