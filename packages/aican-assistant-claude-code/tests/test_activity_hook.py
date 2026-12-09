import io
import json
import logging
import socket
import sys
from datetime import datetime
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from aican_assistant_claude_code.activity_hook import activity_hook_options, main

PROMPT: Final = json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": "Hello"})
AGENT_COMMAND: Final = json.dumps(
    {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": "gh pr checks --watch", "description": "Watch the CI"},
        "agent_id": "a1",
        "agent_type": "general-purpose",
    }
)


def closed() -> io.StringIO:
    event = io.StringIO(PROMPT)
    event.close()
    return event


def arguments(home: Path) -> list[str]:
    return ["--socket", str(home / "a.sock"), "--log-file", str(home / "log" / "bridge.log"), "--log-level", "20"]


def told(home: Path, event: str) -> dict[str, object]:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.bind(str(home / "a.sock"))
        server.listen(1)
        main(arguments(home), event=io.StringIO(event))
        with server.accept()[0] as connection:
            return cast("dict[str, object]", json.loads(connection.makefile().readline()))


def test_the_hook_takes_the_socket_and_the_file_and_the_level_of_the_bridges_log() -> None:
    options = activity_hook_options(
        ["--socket", "/run/a.sock", "--log-file", "/var/log/bridge.log", "--log-level", "10"]
    )
    assert (options.socket, options.log_file, options.log_level) == (
        Path("/run/a.sock"),
        Path("/var/log/bridge.log"),
        logging.DEBUG,
    )


def test_the_hook_needs_the_socket() -> None:
    with pytest.raises(SystemExit):
        _ = activity_hook_options(["--log-file", "/var/log/bridge.log", "--log-level", "20"])


def test_the_hook_needs_the_log_file() -> None:
    with pytest.raises(SystemExit):
        _ = activity_hook_options(["--socket", "/run/a.sock", "--log-level", "20"])


def test_the_hook_needs_the_level_of_the_log() -> None:
    with pytest.raises(SystemExit):
        _ = activity_hook_options(["--socket", "/run/a.sock", "--log-file", "/var/log/bridge.log"])


async def heavy_modules_loaded_by(module: str) -> str:
    probe = f"import sys, {module}; print(sorted({{'pydantic', 'platformdirs'}} & sys.modules.keys()))"
    return (await anyio.run_process([sys.executable, "-c", probe], check=True)).stdout.decode().strip()


@pytest.mark.anyio
async def test_the_hook_starts_without_pydantic_or_platformdirs() -> None:
    assert await heavy_modules_loaded_by("aican_assistant_claude_code.activity_hook") == "[]"


def test_the_hook_tells_the_bridge_that_claude_code_works(tmp_path: Path) -> None:
    assert told(tmp_path, PROMPT) == {"kind": "busy", "tasks": None}


def test_the_hook_tells_an_agents_tool_call_and_when_it_was_made(tmp_path: Path) -> None:
    before = datetime.now().astimezone()
    news = told(tmp_path, AGENT_COMMAND)
    at = datetime.fromisoformat(str(news["at"]))
    assert (news["action"], before <= at <= datetime.now().astimezone()) == ("Watch the CI", True)


def test_the_hook_tells_nothing_of_an_event_it_does_not_know(tmp_path: Path) -> None:
    main(arguments(tmp_path), event=io.StringIO("not json"))
    assert not (tmp_path / "a.sock").exists()


def test_the_hook_logs_an_event_it_cannot_read_and_fails(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with pytest.raises(ValueError, match="closed file"):
        main(arguments(tmp_path), event=closed())
    assert caplog.messages == ["the activity hook failed"]


@pytest.mark.anyio
async def test_the_hook_writes_in_the_bridges_log_that_it_cannot_reach_it(tmp_path: Path) -> None:
    log_file = tmp_path / "log" / "bridge.log"
    command = "from aican_assistant_claude_code.activity_hook import main; main()"
    options = ["--socket", str(tmp_path / "absent.sock"), "--log-file", str(log_file), "--log-level", "20"]
    _ = await anyio.run_process([sys.executable, "-c", command, *options], input=PROMPT.encode(), check=True)
    assert "the activity hook could not tell the bridge that Claude Code is busy" in log_file.read_text(
        encoding="utf-8"
    )
