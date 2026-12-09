import sys
import sysconfig

from aican_assistant.launch import Launch, Refusals, Server, encoded

from aican.configuration.language import language_pack
from aican.configuration.log_config import level_of, logging_of
from aican.configuration.sections import load_settings
from aican.entrypoints.adapters import section_of
from aican.entrypoints.arguments import assistant_launch_options
from aican.entrypoints.tools import declared_tools, ledger, tool_servers
from aican.features.control.abilities.authorize_tools.domain.authorization import reachable


def main(arguments: list[str] | None = None) -> None:
    options = assistant_launch_options(arguments)
    settings = load_settings(options.config)
    accepted = reachable(declared_tools(settings), ledger(settings.command_sheets).load())
    served = tool_servers(accepted, project=options.project, config=options.config)
    pack = language_pack(settings.language)
    launch = Launch(
        section=dict(section_of(settings.assistant)),
        servers={alias: Server(command=command, args=args) for alias, (command, args) in served.items()},
        commands=tuple(tool.command for tool in accepted if tool.command is not None),
        language=settings.language,
        refusals=Refusals(stop=pack.stop_refusal, delegation=pack.delegation_refusal),
        log_file=str(settings.log_file),
        log_level=level_of(logging_of(settings.log_file, settings.log_retention, settings.logging)),
        scripts=sysconfig.get_path("scripts"),
    )
    _ = sys.stdout.write(encoded(launch))
