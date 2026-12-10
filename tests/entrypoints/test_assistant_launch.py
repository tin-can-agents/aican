import io
import json
import logging
import sys
import sysconfig
from pathlib import Path
from typing import Final

import pytest
from aican_assistant.ports import AcceptedTools, ToolServer

from aican.configuration.language import language_pack
from aican.configuration.sections import load_settings
from aican.entrypoints.assistant import accepted_tools
from aican.entrypoints.assistant_launch import main
from aican.entrypoints.command_line import aican
from aican.libraries.console.invocation import Terminal

TRANSPORT: Final = """
[transport]
adapter = "mumble"

[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
"""
STOPWATCH: Final = """
from mcp.server.mcpserver import MCPServer

server = MCPServer("stopwatch")


@server.tool()
def start() -> str:
    return "started"


server.run()
"""
QUIET: Final = Terminal(incoming=io.StringIO(), outgoing=io.StringIO())


def configured(home: Path) -> list[str]:
    server = home / "server.py"
    _ = server.write_text(STOPWATCH, encoding="utf-8")
    config = home / "config.toml"
    lines = (
        'language = "fr"',
        f'log_file = "{home / "aican.log"}"',
        TRANSPORT,
        "[assistant]",
        'adapter = "claude_code"',
        "[assistant.claude_code]",
        'model = "sonnet"',
        "[command_sheets]",
        f'directory = "{home / "sheets"}"',
        "mcp = { timeout = 20.0 }",
        "[[tools]]",
        'alias = "chrono"',
        f'mcp = {{ command = "{sys.executable}", args = ["{server}"] }}',
    )
    _ = config.write_text("\n".join(lines), encoding="utf-8")
    arguments = ["--config", str(config)]
    aican.main([*arguments, "tools", "allow", "chrono"], obj=QUIET, standalone_mode=False)
    return arguments


def test_the_assistant_is_handed_its_section_the_accepted_servers_and_the_words_of_the_language(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    arguments = configured(tmp_path)
    _ = capfd.readouterr()
    main([*arguments, "--project", "/src/aican"])
    pack = language_pack("fr")
    assert json.loads(capfd.readouterr().out) == {
        "section": {"model": "sonnet"},
        "servers": {"chrono": {"command": sys.executable, "args": [str(tmp_path / "server.py")]}},
        "commands": [],
        "language": "fr",
        "refusals": {"stop": pack.stop_refusal, "delegation": pack.delegation_refusal},
        "log_file": str(tmp_path / "aican.log"),
        "log_level": logging.INFO,
        "scripts": sysconfig.get_path("scripts"),
    }


def test_the_bridge_hands_its_assistant_the_accepted_servers_and_commands(tmp_path: Path) -> None:
    arguments = configured(tmp_path)
    config = Path(arguments[1])
    assert accepted_tools(load_settings(config), scripts=Path("/venv/bin"), config=config) == AcceptedTools(
        servers=(ToolServer(name="chrono", command=sys.executable, args=(str(tmp_path / "server.py"),)),),
        commands=(),
    )
