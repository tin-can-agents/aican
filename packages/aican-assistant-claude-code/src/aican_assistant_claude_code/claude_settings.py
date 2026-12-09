import json
import shlex
import sys
from argparse import ArgumentParser, Namespace
from typing import TYPE_CHECKING, Final

from aican_assistant.launch import Launch
from pydantic import TypeAdapter

from aican_assistant_claude_code.hooks import hook_settings
from aican_assistant_claude_code.models import model_settings
from aican_assistant_claude_code.permissions import allow_rules, mcp_servers, permission_settings, server_names
from aican_assistant_claude_code.settings import ClaudeCodeSettings
from aican_assistant_claude_code.words import say_it, say_the_result, tools_left_after_a_stop

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import TextIO

LAUNCH: Final = TypeAdapter(Launch)
ACTIVITY_HOOK: Final = "aican-activity-hook"
TOOL_HOOK: Final = "aican-tool-hook"
SPOKEN_HOOK: Final = "aican-spoken-hook"


class ClaudeSettingsOptions(Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.mcp_servers: bool = False


def claude_settings_options(arguments: list[str] | None) -> ClaudeSettingsOptions:
    parser = ArgumentParser(
        description=(
            "Print the Claude Code settings that register the bridge's hooks, from the launch "
            "`aican-assistant-launch` writes on the standard input."
        )
    )
    _ = parser.add_argument(
        "--mcp-servers",
        action="store_true",
        help="print the MCP configuration of the accepted tools instead of the settings",
    )
    return parser.parse_args(arguments, namespace=ClaudeSettingsOptions())


def claude_settings(launch: Launch, /) -> Mapping[str, object]:
    claude_code = ClaudeCodeSettings.model_validate(dict(launch.section))
    names = server_names(launch.servers)
    run = ["uv", "run", "--project", launch.project, "--frozen", "--quiet"]
    log_file = ["--log-file", launch.log_file, "--log-level", str(launch.log_level)]
    activity = [*run, ACTIVITY_HOOK, "--socket", str(claude_code.activity_socket), *log_file]
    tool_hook = [
        *run,
        TOOL_HOOK,
        "--stop-flag",
        str(claude_code.stop_flag),
        "--stop-reason",
        f"{launch.refusals.stop} {tools_left_after_a_stop(launch.language)}",
        "--delegation-reason",
        launch.refusals.delegation,
        *log_file,
        *(argument for name in names.values() for argument in ("--server", name)),
    ]
    spoken = [
        *run,
        SPOKEN_HOOK,
        "--spoken-flag",
        str(claude_code.spoken_flag),
        "--result-flag",
        str(claude_code.result_flag),
        "--reason",
        say_it(launch.language),
        "--result-reason",
        say_the_result(launch.language),
    ]
    models = model_settings(model=claude_code.model, subagent_model=claude_code.subagent_model)
    hooks = hook_settings(
        activity=shlex.join(activity), tool=shlex.join(tool_hook), spoken=shlex.join([*spoken, *log_file])
    )
    permissions = permission_settings(allow_rules(servers=names.values(), commands=launch.commands))
    return {**hooks, **models, **permissions}


def tool_servers(launch: Launch, /) -> Mapping[str, object]:
    names = server_names(launch.servers)
    return mcp_servers({names[alias]: (server.command, server.args) for alias, server in launch.servers.items()})


def main(arguments: list[str] | None = None, *, launch: TextIO | None = None) -> None:
    options = claude_settings_options(arguments)
    given = LAUNCH.validate_json((launch or sys.stdin).read())
    printed = tool_servers(given) if options.mcp_servers else claude_settings(given)
    _ = sys.stdout.write(json.dumps(printed))
