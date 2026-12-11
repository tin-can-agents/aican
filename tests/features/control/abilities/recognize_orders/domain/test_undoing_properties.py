from dataclasses import replace
from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from aican.features.control.abilities.recognize_orders.domain.repertoire import ToolCommands
from aican.features.control.abilities.recognize_orders.domain.undoing import Inverse, Undo, undo_of
from tests.features.control.abilities.recognize_orders.domain.test_standards import PLAYER, STANDARDS, player

MEMBERS: Final = ("Pause", "Play", "PlayPause", "Next", "Previous", "Stop", "Seek")
NAMES = st.sampled_from(MEMBERS).map(lambda member: f"{PLAYER}.{member}")


def tool(members: list[str], auto: dict[str, bool], undo: dict[str, str]) -> ToolCommands:
    return replace(player("One", *members), auto=auto, undo=undo)


TOOLS = st.builds(
    tool,
    st.lists(st.sampled_from(MEMBERS), unique=True),
    st.dictionaries(NAMES, st.booleans()),
    st.dictionaries(NAMES, NAMES),
)


def undone(tool: ToolCommands) -> list[Undo | None]:
    return [undo_of(tool, command, STANDARDS) for command in tool.commands]


def actions(tool: ToolCommands) -> list[object]:
    return [undo.call.action["runs"] for undo in undone(tool) if isinstance(undo, Inverse)]


@given(TOOLS)
def test_only_an_accepted_command_undoes_another(tool: ToolCommands) -> None:
    assert {*actions(tool)} <= {command.name for command in tool.commands}


@given(TOOLS)
def test_a_command_the_configuration_keeps_for_the_assistant_never_undoes_another(tool: ToolCommands) -> None:
    assert not {*actions(tool)} & {name for name, direct in tool.auto.items() if not direct}
