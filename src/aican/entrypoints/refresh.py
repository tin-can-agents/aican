import sys
from pathlib import Path
from typing import TYPE_CHECKING

import anyio
import click
from rich.console import Console

from aican.configuration.sections import load_settings
from aican.configuration.settings import default_config_file
from aican.entrypoints.tools import authorization, chosen_tools, declared_tools
from aican.features.control.abilities.authorize_tools.implementation.authorize_tools import (
    Authorization,
    recheck,
)
from aican.features.control.abilities.authorize_tools.implementation.terminal_consent import consent_of

if TYPE_CHECKING:
    from aican.features.control.domain.tool import Tool


async def _rechecked(tools: tuple[Tool, ...], ports: Authorization) -> tuple[str, ...]:
    return tuple([await recheck(tool, ports) for tool in tools])


@click.command(
    help=(
        "Draw up again the command sheet of each accepted tool from its standard sources, with no language model. "
        "In a terminal, a new or changed command is asked about; without one, nothing is asked and the tool is "
        "out of reach until it is accepted again."
    )
)
@click.option(
    "--config",
    type=click.Path(path_type=Path, dir_okay=False),
    default=default_config_file,
    help="The TOML settings file, by default aican/config.toml in the user's configuration directory.",
)
@click.option(
    "--alias",
    "aliases",
    multiple=True,
    help="Draw up the sheet of this declared tool only; may be repeated.",
)
def refresh(config: Path, aliases: tuple[str, ...]) -> None:
    settings = load_settings(config)
    tools = chosen_tools(settings, aliases) or declared_tools(settings)
    consent = consent_of(sys.stdin, sys.stderr)
    lines = anyio.run(_rechecked, tools, authorization(settings.command_sheets, consent))
    console = Console(highlight=False)
    for line in lines:
        console.print(line, markup=False, soft_wrap=True)
