import signal
from typing import Final

import click

from aican.entrypoints.commands.running_bridge import signalled
from aican.libraries.console.console import console, said

START: Final = signal.SIGUSR1
STOP: Final = signal.SIGUSR2


@click.command(
    help=(
        "Wake the sleeping bridge and start a voice session, or call it again after a goodbye. With the microphone "
        "and speakers of this machine, nothing else starts one: bind it to a keyboard shortcut."
    )
)
def start() -> None:
    pid = signalled(START)
    said([f"asked the bridge, process {pid}, to start a voice session"], console())


@click.command(
    help=(
        "End the voice session, as a goodbye does. While work is running, the bridge says so aloud and waits: run "
        "the command again, or tell the agent, to stop everything."
    )
)
def stop() -> None:
    pid = signalled(STOP)
    said([f"asked the bridge, process {pid}, to end the voice session"], console())
