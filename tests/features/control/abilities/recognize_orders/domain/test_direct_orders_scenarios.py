from dataclasses import replace
from typing import Final

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Intent,
    NotAnOrder,
    Order,
    Recognition,
    Repertoire,
    ToolCommands,
    recognized,
)
from tests.features.control.abilities.recognize_orders.domain.test_standards import (
    PLAYER,
    ROOT,
    STANDARDS,
    command,
    volume,
)

scenarios("direct_orders.feature")

COMMANDS: Final = (
    *(command(f"{PLAYER}.{member}") for member in ("Play", "Pause", "PlayPause", "Stop", "Next", "Previous")),
    volume(),
    command(f"{ROOT}.Quit"),
    command(f"{ROOT}.Raise"),
    command(f"{PLAYER}.GetPosition", orderable=False),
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
    return ToolCommands(alias="radio", commands=COMMANDS, auto={})


@given(parsers.parse("the configuration sets {command} of the radio to auto"), target_fixture="radio")
def auto_on(radio: ToolCommands, command: str) -> ToolCommands:
    return replace(radio, auto={command: True})


@given(parsers.parse("the configuration sets {command} of the radio not to auto"), target_fixture="radio")
def auto_off(radio: ToolCommands, command: str) -> ToolCommands:
    return replace(radio, auto={command: False})


@when(parsers.parse('the speaker says "{words}"'), target_fixture="recognition")
def says(radio: ToolCommands, words: str) -> Recognition:
    return recognized(words, INTENTS.get(words), Repertoire(tools=(radio,), standards=STANDARDS))


def command_of(recognition: Recognition) -> str | None:
    return recognition.command if isinstance(recognition, Order) else None


@then(parsers.parse("the bridge runs {command} of the radio"))
def runs(recognition: Recognition, command: str) -> None:
    assert command_of(recognition) == command


@then("the words go to the assistant")
def to_the_assistant(recognition: Recognition) -> None:
    assert recognition == NotAnOrder()
