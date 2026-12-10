from collections.abc import Mapping
from typing import Final

import pytest
from mcp import types

from aican.features.control.domain.action import (
    Action,
    Argv,
    DbusMethod,
    DbusProperty,
    DesktopLaunch,
    document_of,
)
from aican.features.control.implementation.served_commands import (
    ServedCommand,
    StaleSheet,
    served_commands,
    stale_sheet,
)

PLAYER: Final = {
    "destination": "org.mpris.MediaPlayer2.vlc",
    "path": "/org/mpris/MediaPlayer2",
    "interface": "org.mpris.MediaPlayer2.Player",
}


def tool(name: str, action: Action | None) -> types.Tool:
    meta = {} if action is None else {"aican/action": document_of(action)}
    return types.Tool.model_validate({"name": name, "inputSchema": {"type": "object", "properties": {}}, "_meta": meta})


SHEET: Final = types.ListToolsResult(
    tools=[
        tool("org.mpris.MediaPlayer2.Player.Seek", DbusMethod(**PLAYER, member="Seek", signature="x", returns="")),
        tool(
            "org.mpris.MediaPlayer2.Player.Volume.Get",
            DbusProperty(**PLAYER, property="Volume", signature="d", operation="get"),
        ),
        tool("launch", DesktopLaunch(entry="/usr/share/applications/vlc.desktop", targets="uris")),
        tool("pr.create", Argv(argv=("gh", "pr", "create"))),
        tool("unknown", None),
    ]
).model_dump_json(by_alias=True, exclude_none=True)


def everything(_name: str, _schema: Mapping[str, object]) -> bool:
    return True


def nothing_but_seek(name: str, _schema: Mapping[str, object]) -> bool:
    return name.endswith(".Seek")


def names(commands: tuple[ServedCommand, ...]) -> list[str]:
    return [command.tool.name for command in commands]


def test_only_the_d_bus_calls_and_launches_of_a_sheet_are_served() -> None:
    assert names(served_commands(SHEET, everything)) == [
        "org.mpris.MediaPlayer2.Player.Seek",
        "org.mpris.MediaPlayer2.Player.Volume.Get",
        "launch",
    ]


def test_only_the_accepted_commands_are_served() -> None:
    assert names(served_commands(SHEET, nothing_but_seek)) == ["org.mpris.MediaPlayer2.Player.Seek"]


@pytest.mark.parametrize("document", [None, "", "{}", "not json"])
def test_no_sheet_or_an_unreadable_one_serves_nothing(document: str | None) -> None:
    assert served_commands(document, everything) == ()


def drawn_before_the_rename(name: str) -> types.Tool:
    return types.Tool.model_validate(
        {
            "name": name,
            "inputSchema": {"type": "object", "properties": {}},
            "_meta": {"voice-bridge/action": document_of(Argv(argv=("gh", "pr", name)))},
        }
    )


OLD_SHEET: Final = types.ListToolsResult(
    tools=[drawn_before_the_rename("create"), drawn_before_the_rename("list")]
).model_dump_json(by_alias=True, exclude_none=True)


def test_a_sheet_whose_commands_carry_the_old_key_is_stale() -> None:
    assert stale_sheet("github", OLD_SHEET) == StaleSheet(alias="github", missing="aican/action")


def test_a_sheet_whose_commands_carry_the_action_key_is_not_stale() -> None:
    assert stale_sheet("lecteur", SHEET) is None


@pytest.mark.parametrize("document", [None, "", "{}", "not json", '{"tools": []}'])
def test_no_sheet_an_unreadable_one_or_an_empty_one_is_not_stale(document: str | None) -> None:
    assert stale_sheet("lecteur", document) is None
