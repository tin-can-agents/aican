import io
import sys
from pathlib import Path
from typing import Final

import click
import pytest

from aican.entrypoints.command_line import aican
from aican.libraries.console.invocation import Terminal

TRANSPORT: Final = """
[assistant.acp]
command = "agent"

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
"""
LAP: Final = """

@server.tool()
def lap() -> str:
    return "lap"
"""
RUN: Final = "\n\nserver.run()\n"
NOWHERE: Final = "aican-no-such-program"


def configured(home: Path, tools: str) -> list[str]:
    config = home / "config.toml"
    _ = config.write_text(
        f'{TRANSPORT}\n{tools}\n[command_sheets]\ndirectory = "{home / "sheets"}"\nmcp = {{ timeout = 20.0 }}\n',
        encoding="utf-8",
    )
    return ["--config", str(config)]


def stopwatch(home: Path, extra: str) -> str:
    server = home / "server.py"
    ran = home / "ran"
    _ = server.write_text(STOPWATCH + extra + RUN, encoding="utf-8")
    return f'[[tools]]\nalias = "chrono"\nmcp = {{ command = "{sys.executable}", args = ["{server}", "{ran}"] }}\n'


def absent(alias: str) -> str:
    return f'[[tools]]\nalias = "{alias}"\ncommand = "{NOWHERE}"\n'


def ran(arguments: list[str]) -> None:
    aican.main(arguments, obj=Terminal(incoming=io.StringIO(""), outgoing=io.StringIO()), standalone_mode=False)


def accepted(home: Path) -> list[str]:
    config = configured(home, stopwatch(home, ""))
    ran([*config, "tools", "allow", "chrono"])
    _ = configured(home, stopwatch(home, LAP))
    return config


def refreshed(arguments: list[str], capfd: pytest.CaptureFixture[str]) -> str:
    _ = capfd.readouterr()
    ran(arguments)
    return capfd.readouterr().out


def test_the_sheet_of_an_accepted_tool_is_drawn_up_again(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    config = configured(tmp_path, stopwatch(tmp_path, ""))
    ran([*config, "tools", "allow", "chrono"])
    assert refreshed([*config, "tools", "refresh"], capfd) == (
        f"chrono: unchanged, still accepted, its sheet is in {tmp_path / 'sheets' / 'chrono.json'} (mcp: 1 command)\n"
    )


def test_without_a_terminal_nor_an_option_a_new_command_is_not_allowed(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    config = accepted(tmp_path)
    assert refreshed([*config, "tools", "refresh"], capfd) == (
        "chrono: no answer, so out of reach until it is accepted\n"
    )


def test_new_commands_are_accepted_beforehand_by_an_option(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    config = accepted(tmp_path)
    assert refreshed([*config, "tools", "refresh", "--accept-new"], capfd).startswith(
        "chrono: accepted with its new commands"
    )


def test_new_commands_are_refused_beforehand_by_an_option(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    config = accepted(tmp_path)
    assert refreshed([*config, "tools", "refresh", "--refuse-new"], capfd) == (
        "chrono: refused, its sheet and its access are removed\n"
    )


def test_new_commands_cannot_be_both_accepted_and_refused(tmp_path: Path) -> None:
    with pytest.raises(click.UsageError, match="cannot be given together"):
        ran([*configured(tmp_path, absent("first")), "tools", "refresh", "--accept-new", "--refuse-new"])


def test_a_tool_not_accepted_is_never_run(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    config = configured(tmp_path, stopwatch(tmp_path, ""))
    assert (refreshed([*config, "tools", "refresh"], capfd), (tmp_path / "ran").exists()) == (
        "chrono: not accepted, so never run\n",
        False,
    )


def test_only_the_tools_named_have_their_sheet_drawn_up(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    config = configured(tmp_path, absent("first") + absent("second"))
    assert refreshed([*config, "tools", "refresh", "second"], capfd) == "second: not accepted, so never run\n"


def test_a_tool_that_is_not_declared_is_a_usage_error(tmp_path: Path) -> None:
    with pytest.raises(click.UsageError, match=r"not declared in \[\[tools\]\]: ghost"):
        ran([*configured(tmp_path, absent("first")), "tools", "refresh", "ghost"])
