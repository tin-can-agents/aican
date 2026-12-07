import io
import json
import sys
from pathlib import Path
from typing import Final

import pytest

from aican.configuration.language import language_pack
from aican.entrypoints.assistant_launch import main
from aican.entrypoints.authorize import main as authorize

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


def configured(home: Path) -> list[str]:
    server = home / "server.py"
    _ = server.write_text(STOPWATCH, encoding="utf-8")
    config = home / "config.toml"
    lines = (
        'language = "fr"',
        f'log_file = "{home / "aican.log"}"',
        TRANSPORT,
        "[assistant.claude_code]",
        'model = "sonnet"',
        "[command_sheets]",
        f'directory = "{home / "sheets"}"',
        "[[tools]]",
        'alias = "chrono"',
        f'mcp = {{ command = "{sys.executable}", args = ["{server}"] }}',
    )
    _ = config.write_text("\n".join(lines), encoding="utf-8")
    arguments = ["--config", str(config)]
    authorize(arguments, answers=io.StringIO("y\n"))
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
        "project": "/src/aican",
    }
