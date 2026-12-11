from dataclasses import replace
from typing import Final

from aican.features.control.abilities.recognize_orders.domain.repertoire import Command, ToolCommands
from aican.features.control.abilities.recognize_orders.domain.undoing import (
    Inverse,
    Undo,
    on_instance,
    restored,
    undo_of,
)
from tests.features.control.abilities.recognize_orders.domain.test_standards import (
    ONE_VALUE,
    PLAYER,
    RESTORED,
    STANDARDS,
    call,
    command,
    player,
    volume,
    volume_read,
)

LIGHT: Final = "org.example.Light"
ON: Final = command(f"{LIGHT}.On")
OFF: Final = command(f"{LIGHT}.Off")
DIM: Final = command(f"{LIGHT}.Dim", ONE_VALUE)
LAMP: Final = ToolCommands(
    alias="Lamp", commands=(ON, OFF, DIM), auto={ON.name: True, OFF.name: True, DIM.name: True}, undo={}, orders={}
)
INSTANCE: Final = "org.example.Light.instance2"


def undone(tool: ToolCommands, of: Command) -> Undo | None:
    return undo_of(tool, of, STANDARDS)


def member(name: str) -> Command:
    return command(f"{PLAYER}.{name}")


def declaring(**undo: str) -> ToolCommands:
    return replace(LAMP, undo={f"{LIGHT}.{name}": f"{LIGHT}.{inverse}" for name, inverse in undo.items()})


def test_a_command_is_undone_as_its_standard_says() -> None:
    assert undone(player("One", "Pause", "Play"), member("Pause")) == Inverse(call=call(member("Play")))


def test_a_command_whose_inverse_is_not_accepted_cannot_be_undone() -> None:
    assert undone(player("One", "Pause"), member("Pause")) is None


def test_a_command_whose_inverse_the_bridge_may_not_run_cannot_be_undone() -> None:
    tool = replace(player("One", "Pause", "Play"), auto={f"{PLAYER}.Play": False})
    assert undone(tool, member("Pause")) is None


def test_a_command_whose_inverse_takes_a_value_cannot_be_undone() -> None:
    tool = replace(player("One"), commands=(member("Pause"), command(f"{PLAYER}.Play", ONE_VALUE)))
    assert undone(tool, member("Pause")) is None


def test_a_command_its_standard_does_not_undo_cannot_be_undone() -> None:
    assert undone(player("One", "Stop", "Play"), member("Stop")) is None


def test_the_standard_wins_over_the_configuration() -> None:
    tool = replace(player("One", "Pause", "Play", "Stop"), undo={f"{PLAYER}.Pause": f"{PLAYER}.Stop"})
    assert undone(tool, member("Pause")) == Inverse(call=call(member("Play")))


def test_the_configuration_undoes_what_the_standard_does_not() -> None:
    tool = replace(player("One", "Stop", "Play"), undo={f"{PLAYER}.Stop": f"{PLAYER}.Play"})
    assert undone(tool, member("Stop")) == Inverse(call=call(member("Play")))


def test_a_value_is_undone_by_the_one_read_before() -> None:
    tool = replace(player("One"), commands=(volume(), volume_read()))
    assert undone(tool, volume()) == RESTORED


def test_a_value_the_tool_does_not_give_cannot_be_undone() -> None:
    assert undone(replace(player("One"), commands=(volume(),)), volume()) is None


def test_a_value_read_only_with_arguments_cannot_be_undone() -> None:
    tool = replace(player("One"), commands=(volume(), replace(volume_read(), parameters=ONE_VALUE)))
    assert undone(tool, volume()) is None


def test_a_command_of_no_standard_cannot_be_undone() -> None:
    assert undone(LAMP, ON) is None


def test_a_command_of_no_standard_is_undone_as_the_configuration_says() -> None:
    assert undone(declaring(On="Off"), ON) == Inverse(call=call(OFF))


def test_an_inverse_is_declared_one_way_only() -> None:
    assert undone(declaring(On="Off"), OFF) is None


def test_an_inverse_declared_that_the_tool_lacks_undoes_nothing() -> None:
    assert undone(declaring(On="Dark"), ON) is None


def test_an_inverse_declared_that_the_bridge_may_not_run_undoes_nothing() -> None:
    assert undone(replace(declaring(On="Off"), auto={ON.name: True}), ON) is None


def test_a_command_that_takes_a_value_is_not_undone_by_a_declared_inverse() -> None:
    assert undone(declaring(Dim="Off"), DIM) is None


def test_the_value_read_is_written_back() -> None:
    assert restored(RESTORED, 0.4) == call(volume(), {"value": 0.4})


def test_nothing_undoes_nothing_on_an_instance() -> None:
    assert on_instance(None, INSTANCE) is None


def test_an_inverse_runs_on_the_instance_of_the_order() -> None:
    assert on_instance(Inverse(call=call(OFF)), INSTANCE) == Inverse(call=call(OFF, instance=INSTANCE))


def test_a_value_is_read_and_written_on_the_instance_of_the_order() -> None:
    assert on_instance(RESTORED, INSTANCE) == replace(
        RESTORED, reading=call(volume_read(), instance=INSTANCE), writing=call(volume(), instance=INSTANCE)
    )
