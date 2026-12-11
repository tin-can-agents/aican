from dataclasses import replace
from pathlib import Path
from typing import Final

from aican.configuration.language import language_pack
from aican.configuration.settings import CommandSheetsSettings
from aican.entrypoints.control.relay import Relay
from aican.entrypoints.control.tools import (
    STATE_FILE,
    Serving,
    own_tool_servers,
    relays,
    stale_sheet_warning,
    stale_sheets,
    waiting_notice,
)
from aican.features.control.abilities.authorize_tools.domain.authorization import acceptance, refusal
from aican.features.control.abilities.authorize_tools.implementation.ledger_file import LedgerFile
from aican.features.control.domain.sheet import NO_HINTS, NO_INPUT, Command, Sheet
from aican.features.control.domain.tool import Server, Tool
from aican.features.control.implementation.sheet_document import StaleSheet, sheet_document

SCRIPTS: Final = Path("/venv/bin")
CONFIG: Final = Path("/home/me/.config/aican/config.toml")


def keyed(alias: str) -> Tool:
    return replace(tool(alias, None, served=True), variables=("KEY",))


def tool(alias: str, command: str | None, server: Server | None = None, *, served: bool = False) -> Tool:
    return Tool(
        alias=alias, command=command, declared={}, ways=(), drawing=None, server=server, served=served, variables=()
    )


def command_line_tool(alias: str) -> Tool:
    return tool(alias, "gh")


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
                action={"kind": "argv", "argv": ["gh", "pr", "create"]},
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


SERVING: Final = Serving(scripts=SCRIPTS, config=CONFIG, sockets=Path("/run/aican/tools"))


def servers(*accepted: Tool) -> dict[str, tuple[str, tuple[str, ...]]]:
    return own_tool_servers(accepted, SERVING)


def test_a_tool_with_its_own_server_is_reached_through_it() -> None:
    chrono = tool("chrono", None, Server(command="stopwatchctl", args=("mcp",)), served=True)
    assert servers(chrono) == {"chrono": ("stopwatchctl", ("mcp",))}


def test_a_tool_with_only_a_command_has_no_server() -> None:
    assert servers(command_line_tool("gh")) == {}


def test_a_tool_the_bridge_serves_is_reached_through_the_service_of_the_bridges_own_environment() -> None:
    assert servers(tool("VLC", None, served=True)) == {
        "VLC": ("/venv/bin/aican-serve-tool", ("--config", str(CONFIG), "--alias", "VLC"))
    }


def test_a_tool_that_needs_a_secret_is_reached_through_the_running_bridge() -> None:
    assert servers(tool("VLC", None, served=True), keyed("weather"), keyed("mail")) == {
        "VLC": ("/venv/bin/aican-serve-tool", ("--config", str(CONFIG), "--alias", "VLC")),
        "weather": ("/venv/bin/aican-serve-tool", ("--through", "/run/aican/tools/0.sock")),
        "mail": ("/venv/bin/aican-serve-tool", ("--through", "/run/aican/tools/1.sock")),
    }


def test_the_bridge_serves_itself_a_tool_that_needs_a_secret() -> None:
    chrono = replace(keyed("chrono"), server=Server(command="stopwatchctl", args=()))
    assert relays((tool("VLC", None, served=True), chrono, keyed("weather")), SERVING) == (
        Relay(
            socket=Path("/run/aican/tools/0.sock"),
            launch=("/venv/bin/aican-serve-tool", ("--config", str(CONFIG), "--alias", "weather")),
        ),
    )


def test_a_variable_the_bridge_does_not_serve_the_tool_with_needs_no_relay() -> None:
    assert relays((replace(keyed("weather"), served=False),), SERVING) == ()
