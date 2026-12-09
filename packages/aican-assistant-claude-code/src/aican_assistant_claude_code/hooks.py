import json
from dataclasses import dataclass
from typing import Final

from aican_assistant_claude_code.json_object import object_of, optional_text_in, text_in


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCall:
    tool: str
    subagent: bool


def tool_call(event: str) -> ToolCall:
    fields = object_of(event)
    return ToolCall(tool=text_in(fields, "tool_name"), subagent=optional_text_in(fields, "agent_id") is not None)


def denial(reason: str) -> str:
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
    )


TURN_EVENTS: Final = ("StopFailure", "SessionEnd")
SPEAKING: Final = "mcp__voice__end_session|mcp__voice__play|mcp__voice__reply"
AGENT_EVENTS: Final = ("SubagentStart", "SubagentStop")

type Command = dict[str, str | bool]
type Matcher = dict[str, str | list[Command]]


def _command(command: str, *, waited: bool) -> Command:
    run: Command = {"type": "command", "command": command}
    return run if waited else {**run, "async": True}


def hook_settings(*, activity: str, tool: str, spoken: str) -> dict[str, dict[str, list[Matcher]]]:
    return {
        "hooks": {
            "PreToolUse": [{"matcher": "*", "hooks": [_command(tool, waited=True), _command(activity, waited=False)]}],
            "PostToolUse": [{"matcher": SPEAKING, "hooks": [_command(spoken, waited=True)]}],
            "UserPromptSubmit": [{"hooks": [_command(activity, waited=False), _command(spoken, waited=True)]}],
            "Stop": [{"hooks": [_command(activity, waited=False), _command(spoken, waited=True)]}],
            **{event: [{"hooks": [_command(activity, waited=False)]}] for event in TURN_EVENTS},
            **{event: [{"hooks": [_command(activity, waited=True)]}] for event in AGENT_EVENTS},
        }
    }
