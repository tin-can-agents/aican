import io
import json
import sys
from pathlib import Path
from typing import Final, cast, override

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


def stopwatch(home: Path, extra: str = "") -> str:
    server = home / "server.py"
    ran = home / "ran"
    _ = server.write_text(STOPWATCH + extra + RUN, encoding="utf-8")
    return f'[[tools]]\nalias = "chrono"\nmcp = {{ command = "{sys.executable}", args = ["{server}", "{ran}"] }}\n'


def absent(alias: str) -> str:
    return f'[[tools]]\nalias = "{alias}"\ncommand = "{NOWHERE}"\n'


def decisions(home: Path) -> dict[str, str]:
    path = home / "sheets" / "authorizations.state.json"
    state = cast("dict[str, dict[str, dict[str, str]]]", json.loads(path.read_text(encoding="utf-8")))
    return {alias: choice["decision"] for alias, choice in state["tools"].items()}


class Typed(io.StringIO):
    @override
    def isatty(self) -> bool:
        return True


def ran(arguments: list[str], incoming: io.StringIO) -> None:
    aican.main(arguments, obj=Terminal(incoming=incoming, outgoing=io.StringIO()), standalone_mode=False)


def settled(config: list[str], answers: str) -> None:
    ran([*config, "tools", "allow"], Typed(answers))


def test_an_accepted_tool_has_its_sheet_drawn_up(tmp_path: Path) -> None:
    settled(configured(tmp_path, stopwatch(tmp_path)), "y\n")
    assert ((tmp_path / "sheets" / "chrono.json").is_file(), decisions(tmp_path)) == (True, {"chrono": "accepted"})


def test_a_refused_tool_is_never_run(tmp_path: Path) -> None:
    settled(configured(tmp_path, stopwatch(tmp_path)), "n\n")
    assert ((tmp_path / "ran").exists(), (tmp_path / "sheets" / "chrono.json").exists(), decisions(tmp_path)) == (
        False,
        False,
        {"chrono": "refused"},
    )


def test_a_tool_left_unanswered_is_never_run(tmp_path: Path) -> None:
    settled(configured(tmp_path, stopwatch(tmp_path)), "")
    assert (tmp_path / "ran").exists() is False


def test_without_a_terminal_nothing_is_asked_nor_decided(tmp_path: Path) -> None:
    ran([*configured(tmp_path, stopwatch(tmp_path)), "tools", "allow"], io.StringIO("y\n"))
    assert ((tmp_path / "ran").exists(), (tmp_path / "sheets").exists()) == (False, False)


def test_a_tool_chosen_before_is_not_asked_about_again(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    settled(configured(tmp_path, absent("grep")), "n\n")
    _ = capsys.readouterr()
    settled(configured(tmp_path, absent("grep")), "")
    assert capsys.readouterr() == ("", "")


def test_an_accepted_tool_no_source_describes_has_no_sheet(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    settled(configured(tmp_path, absent("grep")), "y\n")
    assert capsys.readouterr().out == (
        "grep: accepted, no sheet, so no direct orders (mcp: no MCP server declared; "
        "openapi: no web service declared; dbus: no D-Bus name declared; "
        "cobra: command not found; argcomplete: command not found)\n"
    )


def test_a_tool_removed_from_the_list_loses_its_sheet(tmp_path: Path) -> None:
    settled(configured(tmp_path, stopwatch(tmp_path)), "y\n")
    settled(configured(tmp_path, absent("grep")), "n\n")
    assert ((tmp_path / "sheets" / "chrono.json").exists(), decisions(tmp_path)) == (False, {"grep": "refused"})


def test_a_refused_tool_named_is_allowed_without_a_question(tmp_path: Path) -> None:
    settled(configured(tmp_path, stopwatch(tmp_path)), "n\n")
    ran([*configured(tmp_path, stopwatch(tmp_path)), "tools", "allow", "chrono"], io.StringIO(""))
    assert decisions(tmp_path) == {"chrono": "accepted"}


def test_a_tool_named_is_denied_without_a_question(tmp_path: Path) -> None:
    ran([*configured(tmp_path, absent("grep")), "tools", "deny", "grep"], io.StringIO(""))
    assert decisions(tmp_path) == {"grep": "refused"}


def test_a_tool_that_is_not_declared_is_a_usage_error(tmp_path: Path) -> None:
    with pytest.raises(click.UsageError, match=r"not declared in \[\[tools\]\]: ghost"):
        ran([*configured(tmp_path, absent("grep")), "tools", "allow", "ghost"], io.StringIO(""))


def test_the_tools_are_listed_with_their_state(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = configured(tmp_path, absent("grep") + absent("sed") + absent("awk"))
    ran([*config, "tools", "allow", "grep"], io.StringIO(""))
    ran([*config, "tools", "deny", "sed"], io.StringIO(""))
    _ = capsys.readouterr()
    ran([*config, "tools", "list"], io.StringIO(""))
    assert capsys.readouterr().out == "grep: allowed\nsed: refused\nawk: pending\n"


def test_wrong_settings_are_refused_with_their_report(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    _ = config.write_text("[voice_activity]\nbarge_in = 'soon'\n", encoding="utf-8")
    with pytest.raises(click.ClickException, match="are refused"):
        ran(["--config", str(config), "tools", "list"], io.StringIO(""))


def run(arguments: list[str]) -> None:
    aican.main(arguments, obj=Terminal(incoming=io.StringIO(""), outgoing=io.StringIO()), standalone_mode=False)


def with_a_new_command(home: Path) -> list[str]:
    config = configured(home, stopwatch(home))
    run([*config, "tools", "allow", "chrono"])
    _ = configured(home, stopwatch(home, LAP))
    return config


def refreshed(arguments: list[str], capfd: pytest.CaptureFixture[str]) -> str:
    _ = capfd.readouterr()
    run(arguments)
    return capfd.readouterr().out


def test_the_sheet_of_an_accepted_tool_is_drawn_up_again(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    config = configured(tmp_path, stopwatch(tmp_path))
    run([*config, "tools", "allow", "chrono"])
    assert refreshed([*config, "tools", "refresh"], capfd) == (
        f"chrono: unchanged, still accepted, its sheet is in {tmp_path / 'sheets' / 'chrono.json'} (mcp: 1 command)\n"
    )


def test_without_a_terminal_nor_an_option_a_new_command_is_not_allowed(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    config = with_a_new_command(tmp_path)
    assert refreshed([*config, "tools", "refresh"], capfd) == (
        "chrono: no answer, so out of reach until it is accepted\n"
    )


def test_new_commands_are_accepted_beforehand_by_an_option(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    config = with_a_new_command(tmp_path)
    assert refreshed([*config, "tools", "refresh", "--accept-new"], capfd).startswith(
        "chrono: accepted with its new commands"
    )


def test_new_commands_are_refused_beforehand_by_an_option(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    config = with_a_new_command(tmp_path)
    assert refreshed([*config, "tools", "refresh", "--refuse-new"], capfd) == (
        "chrono: refused, its sheet and its access are removed\n"
    )


def test_new_commands_cannot_be_both_accepted_and_refused(tmp_path: Path) -> None:
    with pytest.raises(click.UsageError, match="cannot be given together"):
        run([*configured(tmp_path, absent("first")), "tools", "refresh", "--accept-new", "--refuse-new"])


def test_a_tool_not_accepted_is_never_run(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    config = configured(tmp_path, stopwatch(tmp_path))
    assert (refreshed([*config, "tools", "refresh"], capfd), (tmp_path / "ran").exists()) == (
        "chrono: not accepted, so never run\n",
        False,
    )


def test_only_the_tools_named_have_their_sheet_drawn_up(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    config = configured(tmp_path, absent("first") + absent("second"))
    assert refreshed([*config, "tools", "refresh", "second"], capfd) == "second: not accepted, so never run\n"


def test_a_tool_that_is_not_declared_cannot_be_drawn_up_again(tmp_path: Path) -> None:
    with pytest.raises(click.UsageError, match=r"not declared in \[\[tools\]\]: ghost"):
        run([*configured(tmp_path, absent("first")), "tools", "refresh", "ghost"])
