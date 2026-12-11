from pathlib import Path
from typing import Final

from mcp import types

from aican.configuration.language import language_pack
from aican.configuration.settings import CommandSheetsSettings
from aican.entrypoints.tools import (
    STATE_FILE,
    own_tool_servers,
    stale_sheet_warning,
    stale_sheets,
    waiting_notice,
)
from aican.features.control.abilities.authorize_tools.domain.authorization import acceptance, refusal
from aican.features.control.abilities.authorize_tools.implementation.ledger_file import LedgerFile
from aican.features.control.domain.action import Argv, document_of
from aican.features.control.domain.tool import McpServer, Tool
from aican.features.control.implementation.served_commands import StaleSheet

SCRIPTS: Final = Path("/venv/bin")
CONFIG: Final = Path("/home/me/.config/aican/config.toml")


def command_line_tool(alias: str) -> Tool:
    return Tool(
        alias=alias, command="gh", mcp=None, dbus=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
    )


def sheet_with_key(key: str) -> str:
    command = types.Tool.model_validate(
        {
            "name": "pr.create",
            "inputSchema": {"type": "object", "properties": {}},
            "_meta": {key: document_of(Argv(argv=("gh", "pr", "create")))},
        }
    )
    return types.ListToolsResult(tools=[command]).model_dump_json(by_alias=True, exclude_none=True)


def shelved(directory: Path, sheets: dict[str, str], accepted: tuple[str, ...]) -> CommandSheetsSettings:
    LedgerFile(directory / STATE_FILE).save(
        {
            alias: acceptance(command_line_tool(alias), None, ())
            if alias in accepted
            else refusal(command_line_tool(alias))
            for alias in sheets
        }
    )
    _ = [(directory / f"{alias}.json").write_text(document, encoding="utf-8") for alias, document in sheets.items()]
    return CommandSheetsSettings(directory=directory)


def stale_among(directory: Path, sheets: dict[str, str], accepted: tuple[str, ...]) -> tuple[StaleSheet, ...]:
    settings = shelved(directory, sheets, accepted)
    return stale_sheets(settings, tuple(map(command_line_tool, sheets)))


def test_an_accepted_tool_whose_sheet_carries_the_old_key_is_found_stale(tmp_path: Path) -> None:
    sheets = {"github": sheet_with_key("voice-bridge/action"), "lecteur": sheet_with_key("aican/action")}
    assert stale_among(tmp_path, sheets, ("github", "lecteur")) == (StaleSheet(alias="github", missing="aican/action"),)


def test_a_refused_tool_whose_sheet_carries_the_old_key_is_not_reported(tmp_path: Path) -> None:
    assert stale_among(tmp_path, {"github": sheet_with_key("voice-bridge/action")}, ()) == ()


def test_an_accepted_tool_without_a_sheet_is_not_reported(tmp_path: Path) -> None:
    LedgerFile(tmp_path / STATE_FILE).save({"github": acceptance(command_line_tool("github"), None, ())})
    settings = CommandSheetsSettings(directory=tmp_path)
    assert stale_sheets(settings, (command_line_tool("github"),)) == ()


def test_the_warning_of_a_stale_sheet_names_the_tool_the_missing_key_and_the_command_that_draws_it_up() -> None:
    assert stale_sheet_warning(StaleSheet(alias="github", missing="aican/action")) == (
        "the sheet of github lists commands but serves none: none of them carries the aican/action key, "
        "so it was likely drawn up before the rename to aican; draw it up again with `aican tools refresh github`"
    )


def notice_of(directory: Path, *waiting: str) -> str:
    settings = shelved(directory, {"github": ""}, ("github",))
    return waiting_notice(settings, tuple(map(command_line_tool, ("github", *waiting))), language_pack("en"))


def test_a_tool_that_waits_is_named_in_the_notice(tmp_path: Path) -> None:
    assert notice_of(tmp_path, "radio") == "A tool is waiting to be accepted in the terminal: radio."


def test_the_tools_that_wait_are_all_named_in_the_notice(tmp_path: Path) -> None:
    assert notice_of(tmp_path, "radio", "lamp") == "Tools are waiting to be accepted in the terminal: radio, lamp."


def test_without_a_tool_that_waits_there_is_no_notice(tmp_path: Path) -> None:
    assert notice_of(tmp_path) == ""


def test_a_tool_with_its_own_mcp_server_is_reached_through_it() -> None:
    chrono = Tool(
        alias="chrono",
        mcp=McpServer(command="stopwatchctl", args=("mcp",)),
        command=None,
        dbus=None,
        dbus_path=None,
        dbus_description=(),
        desktop=None,
        launch=(),
    )
    assert own_tool_servers((chrono,), scripts=SCRIPTS, config=CONFIG) == {"chrono": ("stopwatchctl", ("mcp",))}


def test_a_tool_with_only_a_command_has_no_server() -> None:
    assert (
        own_tool_servers(
            (
                Tool(
                    alias="gh",
                    command="gh",
                    mcp=None,
                    dbus=None,
                    dbus_path=None,
                    dbus_description=(),
                    desktop=None,
                    launch=(),
                ),
            ),
            scripts=SCRIPTS,
            config=CONFIG,
        )
        == {}
    )


def test_an_application_on_d_bus_is_reached_through_the_service_of_the_bridges_own_environment() -> None:
    vlc = Tool(
        alias="VLC",
        dbus="org.mpris.MediaPlayer2.vlc",
        command=None,
        mcp=None,
        dbus_path=None,
        dbus_description=(),
        desktop=None,
        launch=(),
    )
    assert own_tool_servers((vlc,), scripts=SCRIPTS, config=CONFIG) == {
        "VLC": ("/venv/bin/aican-serve-tool", ("--config", str(CONFIG), "--alias", "VLC"))
    }
