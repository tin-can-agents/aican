import io
import json
import logging
import sys
from pathlib import Path
from typing import cast

import anyio
import pytest
from aican_assistant_claude_code.tool_hook import (
    AFTER_A_STOP,
    MAIN_AGENT,
    main,
    must_delegate,
    refused,
    tool_answer,
    tool_hook_options,
)


def main_agent_call(tool: str, tool_input: dict[str, str] | None = None) -> str:
    return json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input or {}})


def subagent_call(tool: str) -> str:
    return json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "agent_id": "a1", "agent_type": "Explore"})


def answer_to(event: str, *, stopped: bool = False) -> str | None:
    return tool_answer(event, stopped=stopped, stop="Stop.", delegation="Delegate.", servers=frozenset({"tool-chrono"}))


def reason(answer: str | None) -> str:
    output = cast("dict[str, dict[str, str]]", json.loads(answer or "{}"))
    return output["hookSpecificOutput"]["permissionDecisionReason"]


def test_a_tool_refused_after_a_stop_is_denied_with_the_reason() -> None:
    assert json.loads(answer_to(subagent_call("Bash"), stopped=True) or "{}") == {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "Stop.",
        }
    }


def test_the_stop_is_told_before_the_delegation() -> None:
    assert reason(answer_to(main_agent_call("Bash"), stopped=True)) == "Stop."


def test_a_tool_the_stop_allows_runs() -> None:
    assert answer_to(main_agent_call("mcp__voice__reply"), stopped=True) is None


def test_a_working_tool_of_the_main_agent_is_denied_with_the_reason() -> None:
    assert reason(answer_to(main_agent_call("Bash"))) == "Delegate."


def test_an_allowed_tool_of_the_main_agent_runs() -> None:
    assert answer_to(main_agent_call("Agent")) is None


def test_a_tool_of_an_accepted_server_runs_for_the_main_agent() -> None:
    assert answer_to(main_agent_call("mcp__tool-chrono__start")) is None


def test_a_tool_of_another_server_is_delegated() -> None:
    assert reason(answer_to(main_agent_call("mcp__tool-other__start"))) == "Delegate."


def test_a_tool_of_an_accepted_server_runs_after_a_stop() -> None:
    assert answer_to(main_agent_call("mcp__tool-chrono__start"), stopped=True) is None


def test_a_subagent_still_uses_a_tool_of_an_accepted_server_after_a_stop() -> None:
    assert answer_to(subagent_call("mcp__tool-chrono__start"), stopped=True) is None


def test_a_tool_of_another_server_is_refused_after_a_stop() -> None:
    assert reason(answer_to(main_agent_call("mcp__tool-other__start"), stopped=True)) == "Stop."


def test_a_working_tool_of_a_subagent_runs() -> None:
    assert answer_to(subagent_call("Bash")) is None


def test_after_a_stop_a_deferred_task_stop_can_be_loaded() -> None:
    assert answer_to(main_agent_call("ToolSearch", {"query": "select:TaskStop"}), stopped=True) is None


def test_after_a_stop_a_tool_search_runs_whatever_it_looks_for() -> None:
    assert answer_to(main_agent_call("ToolSearch", {"query": "select:Bash"}), stopped=True) is None


def test_after_a_stop_the_tasks_can_be_stopped() -> None:
    assert answer_to(main_agent_call("TaskStop", {"task_id": "a1"}), stopped=True) is None


def test_after_a_stop_a_stopped_agent_hands_back_its_report() -> None:
    assert answer_to(subagent_call("SubagentHandback"), stopped=True) is None


def test_after_a_stop_only_speaking_loading_tools_stopping_tasks_and_handing_back_are_allowed() -> None:
    assert frozenset({"mcp__voice__reply", "TaskStop", "ToolSearch", "SubagentHandback"}) == AFTER_A_STOP


def test_the_main_agent_keeps_the_channels_tools() -> None:
    assert {
        "mcp__voice__reply",
        "mcp__voice__end_session",
        "mcp__voice__board",
        "mcp__voice__play",
        "mcp__voice__stop_clip",
    } <= MAIN_AGENT


def test_the_main_agent_may_not_run_commands_or_edit_files() -> None:
    assert MAIN_AGENT.isdisjoint({"Bash", "Edit", "Write"})


def test_a_tool_is_refused_after_a_stop() -> None:
    assert refused("Bash", stopped=True, allowed=frozenset({"mcp__voice__reply"}))


def test_an_allowed_tool_runs_after_a_stop() -> None:
    assert not refused("mcp__voice__reply", stopped=True, allowed=frozenset({"mcp__voice__reply"}))


def test_every_tool_runs_without_a_stop() -> None:
    assert not refused("Bash", stopped=False, allowed=frozenset({"mcp__voice__reply"}))


def test_the_main_agent_must_delegate_a_working_tool() -> None:
    assert must_delegate("Bash", subagent=False, allowed=frozenset({"Agent"}))


def test_the_main_agent_keeps_an_allowed_tool() -> None:
    assert not must_delegate("Agent", subagent=False, allowed=frozenset({"Agent"}))


def test_a_subagent_never_delegates() -> None:
    assert not must_delegate("Bash", subagent=True, allowed=frozenset({"Agent"}))


def log_options(home: Path) -> list[str]:
    return ["--log-file", str(home / "log" / "bridge.log"), "--log-level", "10"]


def options(home: Path, *servers: str) -> list[str]:
    stop_flag = home / "stop"
    _ = stop_flag.write_text("", encoding="utf-8")
    reasons = ["--stop-reason", "Stopped.", "--delegation-reason", "Delegate."]
    accepted = [argument for server in servers for argument in ("--server", server)]
    return ["--stop-flag", str(stop_flag), *reasons, *log_options(home), *accepted]


def test_the_hook_takes_its_stop_flag_reasons_log_file_and_servers_on_the_command_line(tmp_path: Path) -> None:
    assert vars(tool_hook_options(options(tmp_path, "tool-vlc"))) == {
        "stop_flag": tmp_path / "stop",
        "stop_reason": "Stopped.",
        "delegation_reason": "Delegate.",
        "log_file": tmp_path / "log" / "bridge.log",
        "log_level": logging.DEBUG,
        "servers": ["tool-vlc"],
    }


def test_the_hook_needs_the_reasons_it_gives() -> None:
    with pytest.raises(SystemExit):
        _ = tool_hook_options(["--stop-flag", "/run/stop", "--log-file", "/var/log/bridge.log", "--log-level", "20"])


def test_the_hook_refuses_a_tool_after_a_stop_with_the_reason_it_was_given(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(options(tmp_path), event=io.StringIO(subagent_call("Bash")))
    assert reason(capsys.readouterr().out) == "Stopped."


def test_the_hook_lets_an_accepted_tool_stop_its_application_after_a_stop(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(options(tmp_path, "tool-vlc"), event=io.StringIO(main_agent_call("mcp__tool-vlc__Stop")))
    assert capsys.readouterr().out == ""


def test_the_hook_logs_an_event_it_cannot_read_and_fails(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with pytest.raises(ValueError, match="Expecting value"):
        main(options(tmp_path), event=io.StringIO("not json"))
    assert caplog.messages == ["the tool hook failed"]


async def heavy_modules_loaded_by(module: str) -> str:
    probe = f"import sys, {module}; print(sorted({{'pydantic', 'platformdirs'}} & sys.modules.keys()))"
    return (await anyio.run_process([sys.executable, "-c", probe], check=True)).stdout.decode().strip()


@pytest.mark.anyio
async def test_the_hook_starts_without_pydantic_or_platformdirs() -> None:
    assert await heavy_modules_loaded_by("aican_assistant_claude_code.tool_hook") == "[]"


def test_the_hook_needs_the_stop_flag(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        _ = tool_hook_options(options(tmp_path)[2:])
