import io
import sys
from pathlib import Path
from typing import Final

import pytest
from click.testing import CliRunner, Result

from aican.entrypoints.authorize import main as authorize
from aican.entrypoints.refresh import refresh

TRANSPORT: Final = """
[transport]
adapter = "mumble"

[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
"""
STOPWATCH: Final = """
import pathlib
import sys

from mcp.server.mcpserver import MCPServer

pathlib.Path(sys.argv[1]).touch()
server = MCPServer("stopwatch")


@server.tool()
def start() -> str:
    return "started"


server.run()
"""
NOWHERE: Final = "aican-no-such-program"


def configured(home: Path, tools: str) -> list[str]:
    config = home / "config.toml"
    _ = config.write_text(
        f'{TRANSPORT}\n{tools}\n[command_sheets]\ndirectory = "{home / "sheets"}"\nmcp = {{ timeout = 20.0 }}\n',
        encoding="utf-8",
    )
    return ["--config", str(config)]


def stopwatch(home: Path) -> str:
    server = home / "server.py"
    ran = home / "ran"
    _ = server.write_text(STOPWATCH, encoding="utf-8")
    return f'[[tools]]\nalias = "chrono"\nmcp = {{ command = "{sys.executable}", args = ["{server}", "{ran}"] }}\n'


def absent(alias: str) -> str:
    return f'[[tools]]\nalias = "{alias}"\ncommand = "{NOWHERE}"\n'


def accepted(arguments: list[str]) -> list[str]:
    authorize(arguments, answers=io.StringIO("y\n"))
    return arguments


def refreshed(arguments: list[str]) -> Result:
    return CliRunner().invoke(refresh, arguments)


def test_the_sheet_of_an_accepted_tool_is_drawn_up_again(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    arguments = accepted(configured(tmp_path, stopwatch(tmp_path)))
    _ = capfd.readouterr()
    refresh.main(arguments, standalone_mode=False)
    assert capfd.readouterr().out == (
        f"chrono: unchanged, still accepted, its sheet is in {tmp_path / 'sheets' / 'chrono.json'} (mcp: 1 command)\n"
    )


def test_a_tool_not_accepted_is_never_run(tmp_path: Path) -> None:
    result = refreshed(configured(tmp_path, stopwatch(tmp_path)))
    assert (result.output, (tmp_path / "ran").exists()) == ("chrono: not accepted, so never run\n", False)


def test_only_the_tools_named_have_their_sheet_drawn_up(tmp_path: Path) -> None:
    result = refreshed([*configured(tmp_path, absent("first") + absent("second")), "--alias", "second"])
    assert result.output == "second: not accepted, so never run\n"


def test_a_tool_that_is_not_declared_is_refused(tmp_path: Path) -> None:
    result = refreshed([*configured(tmp_path, absent("first")), "--alias", "ghost"])
    assert (result.exit_code, "not declared in [[tools]]: ghost" in result.output) == (1, True)
