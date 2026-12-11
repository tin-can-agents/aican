import signal

import click

from aican.entrypoints.commands.running_bridge import signalled
from aican.libraries.console.console import console, said


@click.command(
    help=(
        "Ask the running bridge to reload its settings, by sending SIGHUP to the process that its PID file, "
        "in the user's runtime directory, names. The bridge's log says what changed."
    )
)
def reload() -> None:
    pid = signalled(signal.SIGHUP)
    said([f"asked the bridge, process {pid}, to reload its settings; its log says what changed"], console())
