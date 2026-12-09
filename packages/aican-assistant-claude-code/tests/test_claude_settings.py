import io
import json
import shlex
from dataclasses import replace
from typing import Final, cast

import pytest
from aican_assistant.launch import Launch, Refusals, Server, encoded
from aican_assistant_claude_code.claude_settings import main
from aican_assistant_claude_code.words import say_it, say_the_result, tools_left_after_a_stop
from pydantic import ValidationError

LAUNCH: Final = Launch(
    section={
        "model": "sonnet",
        "activity_socket": "/run/aican/activity.sock",
        "stop_flag": "/run/aican/stop",
        "spoken_flag": "/run/aican/spoken",
        "result_flag": "/run/aican/result",
    },
    servers={"VLC": Server(command="uv", args=("run", "aican-serve-tool", "--alias", "VLC"))},
    commands=("chrono", "rm -rf /"),
    language="fr",
    refusals=Refusals(stop="Arrêt.", delegation="Délègue."),
    log_file="/var/log/aican.log",
    log_level=10,
    project="/src/aican",
)
RUN: Final = ["uv", "run", "--project", "/src/aican", "--frozen", "--quiet"]

type Settings = dict[str, object]


def printed(capsys: pytest.CaptureFixture[str], launch: Launch, *arguments: str) -> Settings:
    main(list(arguments), launch=io.StringIO(encoded(launch)))
    return cast("Settings", json.loads(capsys.readouterr().out))


def hook_command(settings: Settings, event: str, index: int) -> list[str]:
    hooks = cast("dict[str, list[dict[str, list[dict[str, str]]]]]", settings["hooks"])
    return shlex.split(hooks[event][0]["hooks"][index]["command"])


def test_the_servers_of_the_accepted_tools_are_named_for_claude_code(capsys: pytest.CaptureFixture[str]) -> None:
    assert printed(capsys, LAUNCH, "--mcp-servers") == {
        "mcpServers": {
            "tool-vlc": {"type": "stdio", "command": "uv", "args": ["run", "aican-serve-tool", "--alias", "VLC"]}
        }
    }


def test_the_tool_hook_refuses_after_a_stop_with_the_bridges_words_and_the_tools_left(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert hook_command(printed(capsys, LAUNCH), "PreToolUse", 0) == [
        *RUN,
        "aican-tool-hook",
        "--stop-flag",
        "/run/aican/stop",
        "--stop-reason",
        f"Arrêt. {tools_left_after_a_stop('fr')}",
        "--delegation-reason",
        "Délègue.",
        "--log-file",
        "/var/log/aican.log",
        "--log-level",
        "10",
        "--server",
        "tool-vlc",
    ]


def test_the_activity_hook_tells_the_socket_of_the_section(capsys: pytest.CaptureFixture[str]) -> None:
    assert hook_command(printed(capsys, LAUNCH), "Stop", 0) == [
        *RUN,
        "aican-activity-hook",
        "--socket",
        "/run/aican/activity.sock",
        "--log-file",
        "/var/log/aican.log",
        "--log-level",
        "10",
    ]


SPOKEN_HOOK: Final = [
    *RUN,
    "aican-spoken-hook",
    "--spoken-flag",
    "/run/aican/spoken",
    "--result-flag",
    "/run/aican/result",
    "--reason",
    say_it("fr"),
    "--result-reason",
    say_the_result("fr"),
    "--log-file",
    "/var/log/aican.log",
    "--log-level",
    "10",
]


def test_the_spoken_hook_asks_in_the_bridges_language_to_say_an_unsaid_turn_or_a_works_result(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert hook_command(printed(capsys, LAUNCH), "Stop", 1) == SPOKEN_HOOK


def test_the_spoken_hook_learns_when_a_turn_opens(capsys: pytest.CaptureFixture[str]) -> None:
    assert hook_command(printed(capsys, LAUNCH), "UserPromptSubmit", 1) == SPOKEN_HOOK


def test_the_session_runs_on_the_model_of_the_section(capsys: pytest.CaptureFixture[str]) -> None:
    assert printed(capsys, LAUNCH)["model"] == "sonnet"


def test_the_accepted_servers_and_the_nameable_commands_are_allowed(capsys: pytest.CaptureFixture[str]) -> None:
    assert printed(capsys, LAUNCH)["permissions"] == {"allow": ["mcp__tool-vlc", "Bash(chrono)", "Bash(chrono *)"]}


def test_a_section_claude_code_does_not_know_is_refused() -> None:
    launch = replace(LAUNCH, section={"x": 1})
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        main([], launch=io.StringIO(encoded(launch)))
