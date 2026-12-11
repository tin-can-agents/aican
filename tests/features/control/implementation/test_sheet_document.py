import json
from collections.abc import Mapping
from typing import cast

import pytest

from aican.features.control.domain.action import Argv, DbusMethod, DbusProperty, DesktopLaunch, McpTool
from aican.features.control.domain.sheet import NO_HINTS, NO_INPUT, Command, Hints, Sheet, failed, listed
from aican.features.control.implementation.sheet_document import (
    StaleSheet,
    served_commands,
    sheet_document,
    stale_sheet,
)

PAUSE = Command(
    name="org.mpris.MediaPlayer2.Player.Pause",
    title="Pause",
    action=DbusMethod(
        destination="org.mpris.MediaPlayer2.vlc",
        path="/org/mpris/MediaPlayer2",
        interface="org.mpris.MediaPlayer2.Player",
        member="Pause",
        signature="",
        returns="",
    ),
    description="",
    input_schema=NO_INPUT,
    hints=NO_HINTS,
)
VOLUME = Command(
    name="org.mpris.MediaPlayer2.Player.Volume.Get",
    title="Volume",
    hints=Hints(read_only=True, destructive=None, idempotent=None, open_world=None),
    action=DbusProperty(
        destination="org.mpris.MediaPlayer2.vlc",
        path="/org/mpris/MediaPlayer2",
        interface="org.mpris.MediaPlayer2.Player",
        property="Volume",
        signature="d",
        operation="get",
    ),
    description="",
    input_schema=NO_INPUT,
)
CREATE = Command(
    name="pr.create",
    title="pr create",
    description="Create one",
    action=Argv(argv=("/usr/bin/gh", "pr")),
    input_schema=NO_INPUT,
    hints=NO_HINTS,
)
LAP = Command(
    name="lap",
    title="lap",
    hints=Hints(read_only=False, destructive=False, idempotent=True, open_world=False),
    action=McpTool(name="lap"),
    description="",
    input_schema=NO_INPUT,
)
LAUNCH = Command(
    name="launch",
    title="Launch VLC media player",
    action=DesktopLaunch(entry="/usr/share/applications/vlc.desktop", targets="uris"),
    description="",
    input_schema=NO_INPUT,
    hints=NO_HINTS,
)
SHEET = Sheet(
    alias="VLC",
    source="dbus",
    tried=(failed("mcp", "no MCP server declared"), listed("dbus", (PAUSE, VOLUME))),
    commands=(PAUSE, VOLUME, CREATE, LAP, LAUNCH),
)


LISTED_BY_AN_EARLIER_VERSION = json.dumps({"tools": [{"name": "Pause", "inputSchema": {"type": "object"}}]})


def everything(_name: str, _schema: Mapping[str, object]) -> bool:
    return True


def nothing_but_pause(name: str, _schema: Mapping[str, object]) -> bool:
    return name.endswith(".Pause")


def read(sheet: Sheet) -> dict[str, object]:
    return cast("dict[str, object]", json.loads(sheet_document(sheet)))


def commands(sheet: Sheet) -> list[dict[str, object]]:
    return cast("list[dict[str, object]]", read(sheet)["commands"])


def test_a_sheet_names_its_alias_its_source_and_every_source_tried() -> None:
    assert (read(SHEET)["alias"], read(SHEET)["source"], read(SHEET)["tried"]) == (
        "VLC",
        "dbus",
        [{"source": "mcp", "outcome": "no MCP server declared"}, {"source": "dbus", "outcome": "2 commands"}],
    )


def test_a_sheet_holds_only_that_and_its_commands() -> None:
    assert set(read(SHEET)) == {"alias", "source", "tried", "commands"}


def test_each_command_says_how_it_is_run() -> None:
    assert [each["action"] for each in commands(SHEET)] == [
        {
            "kind": "dbus-method",
            "destination": "org.mpris.MediaPlayer2.vlc",
            "path": "/org/mpris/MediaPlayer2",
            "interface": "org.mpris.MediaPlayer2.Player",
            "member": "Pause",
            "signature": "",
            "returns": "",
        },
        {
            "kind": "dbus-property",
            "destination": "org.mpris.MediaPlayer2.vlc",
            "path": "/org/mpris/MediaPlayer2",
            "interface": "org.mpris.MediaPlayer2.Player",
            "property": "Volume",
            "signature": "d",
            "operation": "get",
        },
        {"kind": "argv", "argv": ["/usr/bin/gh", "pr"]},
        {"kind": "mcp-tool", "name": "lap"},
        {"kind": "desktop-launch", "entry": "/usr/share/applications/vlc.desktop", "targets": "uris"},
    ]


def test_a_command_keeps_its_name_title_description_and_parameters() -> None:
    assert {key: value for key, value in commands(SHEET)[2].items() if key != "action"} == {
        "name": "pr.create",
        "title": "pr create",
        "description": "Create one",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    }


def test_a_command_keeps_its_hints() -> None:
    assert commands(SHEET)[3]["hints"] == {
        "read_only": False,
        "destructive": False,
        "idempotent": True,
        "open_world": False,
    }


def test_a_command_read_again_is_the_one_written() -> None:
    assert served_commands(sheet_document(SHEET), everything) == (PAUSE, VOLUME, LAUNCH)


def test_only_the_accepted_commands_are_served() -> None:
    assert served_commands(sheet_document(SHEET), nothing_but_pause) == (PAUSE,)


def test_a_command_whose_action_is_unknown_is_not_served() -> None:
    document = sheet_document(SHEET).replace("dbus-method", "teleport")
    assert served_commands(document, everything) == (VOLUME, LAUNCH)


@pytest.mark.parametrize("document", [None, "", "{}", "not json", LISTED_BY_AN_EARLIER_VERSION])
def test_no_sheet_or_an_unreadable_one_serves_nothing(document: str | None) -> None:
    assert served_commands(document, everything) == ()


@pytest.mark.parametrize("document", ["", "{}", "not json", LISTED_BY_AN_EARLIER_VERSION])
def test_a_sheet_that_cannot_be_read_is_stale(document: str) -> None:
    assert stale_sheet("lecteur", document) == StaleSheet(alias="lecteur")


@pytest.mark.parametrize("document", [None, sheet_document(SHEET)])
def test_no_sheet_or_one_that_can_be_read_is_not_stale(document: str | None) -> None:
    assert stale_sheet("lecteur", document) is None
