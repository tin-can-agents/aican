import sys
from pathlib import Path
from typing import cast

import click
from aican_kernel.commands import Command
from aican_kernel.discovery import registered_commands

from aican.configuration.settings import default_config_file
from aican.entrypoints.commands import listening as listenings
from aican.entrypoints.commands import session as sessions
from aican.entrypoints.commands import transport as transports
from aican.entrypoints.commands.adapter_commands import adapter_groups, merged
from aican.entrypoints.commands.authorize import allow, deny, listed, refresh
from aican.entrypoints.commands.history import clear
from aican.entrypoints.commands.reload import reload
from aican.entrypoints.commands.service import install, run, stop, uninstall
from aican.libraries.console.invocation import Invocation, Terminal


@click.group(
    help="Run the commands of the voice bridge: its service, its tools, its settings and the commands of its adapters."
)
@click.option(
    "--config",
    type=click.Path(path_type=Path, dir_okay=False),
    default=default_config_file,
    help="The TOML settings file, by default aican/config.toml in the user's configuration directory.",
)
@click.pass_context
def aican(context: click.Context, config: Path) -> None:
    given = cast("object", context.obj)
    terminal = given if isinstance(given, Terminal) else Terminal(incoming=sys.stdin, outgoing=sys.stderr)
    context.obj = Invocation(config=config, terminal=terminal)


@aican.group(help="Allow, deny and list the tools declared in [[tools]], and draw up their command sheets.")
def tools() -> None:
    pass


@aican.group(help="Act on the settings of the running bridge.")
def settings() -> None:
    pass


@aican.group(help="Run the bridge, which joins the call and launches the agent, or install it as a service.")
def service() -> None:
    pass


@aican.group(help="Act on the history kept of what the agent says and does.")
def history() -> None:
    pass


history.add_command(clear)


@aican.group(help="Start and end a voice session of the running bridge.")
def session() -> None:
    pass


@aican.group(help="Pause and resume what the running bridge hears, during a voice session.")
def listening() -> None:
    pass


@aican.group(
    help=(
        "Choose the transport of the running bridge for the session, list those its settings allow, and run the "
        "commands of the transport adapters."
    )
)
def transport() -> None:
    pass


transport.add_command(transports.use)
transport.add_command(transports.listed)
listening.add_command(listenings.pause)
listening.add_command(listenings.resume)
session.add_command(sessions.start)
session.add_command(sessions.stop)
service.add_command(install)
service.add_command(run)
service.add_command(stop)
service.add_command(uninstall)
tools.add_command(allow)
tools.add_command(deny)
tools.add_command(listed)
tools.add_command(refresh)
settings.add_command(reload)
aican.commands.update(
    merged(
        aican.commands,
        adapter_groups([(name, command) for name, command in registered_commands() if isinstance(command, Command)]),
    )
)
