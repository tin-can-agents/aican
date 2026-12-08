import logging
import sys
from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import TYPE_CHECKING, Final

from aican_assistant_claude_code.hook_log import log_hook_to
from aican_assistant_claude_code.hooks import denial, tool_call
from aican_assistant_claude_code.permissions import served_by
from aican_assistant_claude_code.settings import default_stop_flag

if TYPE_CHECKING:
    from typing import TextIO

logger = logging.getLogger(__name__)

AFTER_A_STOP: Final = frozenset({"mcp__voice__reply", "TaskStop", "ToolSearch", "SubagentHandback"})
MAIN_AGENT: Final = frozenset(
    {
        "mcp__voice__reply",
        "mcp__voice__end_session",
        "mcp__voice__board",
        "mcp__voice__play",
        "mcp__voice__stop_clip",
        "Agent",
        "SendMessage",
        "TaskStop",
        "ListAgents",
        "Read",
        "Grep",
        "Glob",
        "ToolSearch",
        "Skill",
        "Workflow",
        "ScheduleWakeup",
        "CronCreate",
        "CronList",
        "CronDelete",
        "TaskCreate",
        "TaskGet",
        "TaskList",
        "TaskUpdate",
        "TodoWrite",
    }
)


class ToolHookOptions(Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.stop_flag: Path = default_stop_flag()
        self.stop_reason: str = ""
        self.delegation_reason: str = ""
        self.log_file: Path = Path()
        self.servers: list[str] = []


def tool_hook_options(arguments: list[str] | None) -> ToolHookOptions:
    parser = ArgumentParser(description="Refuse Claude Code's tools after a stop, and the main agent's working tools.")
    _ = parser.add_argument("--stop-flag", type=Path, help="the file whose presence refuses the tools")
    _ = parser.add_argument(
        "--stop-reason", required=True, help="what Claude is told when a tool is refused after a stop"
    )
    _ = parser.add_argument(
        "--delegation-reason", required=True, help="what Claude is told when the main agent must delegate a tool"
    )
    _ = parser.add_argument(
        "--log-file", type=Path, required=True, help="the bridge's log file, where a failure is written"
    )
    _ = parser.add_argument(
        "--server",
        action="append",
        dest="servers",
        help="an MCP server of an accepted tool, which the main agent may use; may be repeated",
    )
    return parser.parse_args(arguments, namespace=ToolHookOptions())


def refused(tool: str, *, stopped: bool, allowed: frozenset[str]) -> bool:
    return stopped and tool not in allowed


def must_delegate(tool: str, *, subagent: bool, allowed: frozenset[str]) -> bool:
    return not subagent and tool not in allowed


def tool_answer(event: str, *, stopped: bool, stop: str, delegation: str, servers: frozenset[str]) -> str | None:
    call = tool_call(event)
    if served_by(call.tool, servers):
        return None
    if refused(call.tool, stopped=stopped, allowed=AFTER_A_STOP):
        return denial(stop)
    if must_delegate(call.tool, subagent=call.subagent, allowed=MAIN_AGENT):
        return denial(delegation)
    return None


def main(arguments: list[str] | None = None, *, event: TextIO | None = None) -> None:
    options = tool_hook_options(arguments)
    log_hook_to(options.log_file)
    try:
        answer = tool_answer(
            (event or sys.stdin).read(),
            stopped=options.stop_flag.exists(),
            stop=options.stop_reason,
            delegation=options.delegation_reason,
            servers=frozenset(options.servers),
        )
        if answer is not None:
            _ = sys.stdout.write(answer)
    except Exception:
        logger.exception("the tool hook failed")
        raise
