from dataclasses import replace
from typing import Final

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Intent,
    NotAnOrder,
    Order,
    Recognition,
    Unnamed,
    recognized,
)
from aican.features.control.abilities.recognize_orders.domain.repertoire import Declared, Repertoire, ToolCommands
from aican.features.control.abilities.recognize_orders.domain.undoing import Inverse, Restoring, Undo
from tests.features.control.abilities.recognize_orders.domain.test_standards import (
    PLAYER,
    ROOT,
    STANDARDS,
    call,
    command,
    volume,
    volume_read,
)

scenarios("direct_orders.feature")

COMMANDS: Final = (
    *(command(f"{PLAYER}.{member}") for member in ("Play", "Pause", "PlayPause", "Stop", "Next", "Previous")),
    volume(),
    volume_read(),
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
    return ToolCommands(alias="radio", commands=COMMANDS, auto={}, undo={}, orders={})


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


@given(parsers.parse("the configuration declares that {inverse} undoes {command} of the radio"), target_fixture="radio")
def declares(radio: ToolCommands, inverse: str, command: str) -> ToolCommands:
    return replace(radio, undo={command: inverse})


def undo_of(recognition: Recognition) -> Undo | None:
    return recognition.undo if isinstance(recognition, Order) else None


@then("the bridge runs the order on the tools that play")
def runs_on_what_plays(recognition: Recognition) -> None:
    assert isinstance(recognition, Unnamed)


@then(parsers.re(r"(?P<inverse>org\S+) undoes the order"))
def undone_by(recognition: Recognition, inverse: str) -> None:
    assert undo_of(recognition) == Inverse(call=call(command(inverse)))


@then(parsers.parse("the value of {reading} undoes the order"))
def restored_from(recognition: Recognition, reading: str) -> None:
    assert undo_of(recognition) == Restoring(reading=call(command(reading)), writing=call(volume()), parameter="value")


@then("nothing undoes the order")
def not_undone(recognition: Recognition) -> None:
    assert (isinstance(recognition, Order), undo_of(recognition)) == (True, None)


ACTIONS: Final[dict[str, dict[str, object]]] = {
    "a program": {"kind": "argv", "argv": ["/usr/bin/radio", "wake-up"]},
    "a tool of an MCP server": {"kind": "mcp-tool", "name": "wake_up", "command": "radio", "args": []},
}


@given(parsers.re(r"the radio is (?P<kind>a program|a tool of an MCP server)"), target_fixture="radio")
def of_no_standard(radio: ToolCommands, kind: str) -> ToolCommands:
    woken = replace(command("wake_up"), title="wake_up", action=ACTIONS[kind])
    return replace(radio, commands=(woken,))


@given(parsers.parse("the configuration declares {command} of the radio as {standard}"), target_fixture="radio")
def declares_as(radio: ToolCommands, command: str, standard: str) -> ToolCommands:
    return replace(radio, orders={standard: Declared(command=command, scale=None)})
