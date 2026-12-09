import json
from typing import Final

from aican_assistant.launch import Launch, Refusals, Server, encoded

LAUNCH: Final = Launch(
    section={"model": "sonnet"},
    servers={"vlc": Server(command="vlc-mcp", args=("--stdio",))},
    commands=("chrono",),
    language="fr",
    refusals=Refusals(stop="Stop.", delegation="Delegate."),
    log_file="/var/log/aican.log",
    log_level=10,
    scripts="/src/aican/.venv/bin",
)


def test_a_launch_is_written_as_json_with_its_servers_and_refusals_as_objects() -> None:
    assert json.loads(encoded(LAUNCH)) == {
        "section": {"model": "sonnet"},
        "servers": {"vlc": {"command": "vlc-mcp", "args": ["--stdio"]}},
        "commands": ["chrono"],
        "language": "fr",
        "refusals": {"stop": "Stop.", "delegation": "Delegate."},
        "log_file": "/var/log/aican.log",
        "log_level": 10,
        "scripts": "/src/aican/.venv/bin",
    }
