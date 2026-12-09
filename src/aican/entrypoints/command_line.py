import click

from aican.entrypoints.refresh import refresh
from aican.entrypoints.reload import reload


@click.group(help="Run the commands of the voice bridge: its tools and its settings.")
def aican() -> None:
    pass


@aican.group(help="Draw up the command sheets of the tools declared in [[tools]].")
def tools() -> None:
    pass


@aican.group(help="Act on the settings of the running bridge.")
def settings() -> None:
    pass


tools.add_command(refresh)
settings.add_command(reload)
