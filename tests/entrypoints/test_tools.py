from pathlib import Path
from typing import Final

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
from aican.features.control.domain.action import Argv
from aican.features.control.domain.sheet import NO_HINTS, NO_INPUT, Command, Sheet
from aican.features.control.domain.tool import McpServer, Tool
from aican.features.control.implementation.sheet_document import StaleSheet, sheet_document

SCRIPTS: Final = Path("/venv/bin")
CONFIG: Final = Path("/home/me/.config/aican/config.toml")


def command_line_tool(alias: str) -> Tool:
    return Tool(
        alias=alias, command="gh", mcp=None, dbus=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
    )


READABLE: Final = sheet_document(
    Sheet(
        alias="github",
        source="cobra",
        tried=(),
        commands=(
            Command(
                name="pr.create",
                title="pr create",
                description="",
                input_schema=NO_INPUT,
                hints=NO_HINTS,
                action=Argv(argv=("gh", "pr", "create")),
            ),
        ),
    )
)
UNREADABLE: Final = '{"tools": []}'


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


def test_an_accepted_tool_whose_sheet_cannot_be_read_is_found_stale(tmp_path: Path) -> None:
    sheets = {"github": UNREADABLE, "lecteur": READABLE}
    assert stale_among(tmp_path, sheets, ("github", "lecteur")) == (StaleSheet(alias="github"),)


def test_a_refused_tool_whose_sheet_cannot_be_read_is_not_reported(tmp_path: Path) -> None:
    assert stale_among(tmp_path, {"github": UNREADABLE}, ()) == ()


def test_an_accepted_tool_without_a_sheet_is_not_reported(tmp_path: Path) -> None:
    LedgerFile(tmp_path / STATE_FILE).save({"github": acceptance(command_line_tool("github"), None, ())})
    settings = CommandSheetsSettings(directory=tmp_path)
    assert stale_sheets(settings, (command_line_tool("github"),)) == ()


def test_the_warning_of_a_stale_sheet_names_the_tool_and_the_command_that_draws_it_up() -> None:
    assert stale_sheet_warning(StaleSheet(alias="github")) == (
        "the sheet of github cannot be read, so it serves no command: an earlier version of aican likely drew it up; "
        "draw it up again with `aican tools refresh github`"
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
