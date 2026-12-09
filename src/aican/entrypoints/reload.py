import os
import signal
from typing import TYPE_CHECKING, assert_never

import click
from platformdirs import user_runtime_path

from aican.configuration.settings import APP_NAME
from aican.libraries.console.console import console, said
from aican.libraries.pid_file.pid_file import Absent, Running, Stale, Unnamed, holder

if TYPE_CHECKING:
    from pathlib import Path


def pid_file() -> Path:
    return user_runtime_path(APP_NAME) / "bridge.pid"


@click.command(
    help=(
        "Ask the running bridge to reload its settings, by sending SIGHUP to the process that its PID file, "
        "in the user's runtime directory, names. The bridge's log says what changed."
    )
)
def reload() -> None:
    found = holder(pid_file())
    match found:
        case Running(pid=pid):
            os.kill(pid, signal.SIGHUP)
            said([f"asked the bridge, process {pid}, to reload its settings; its log says what changed"], console())
        case Absent(path=path):
            message = f"no bridge runs: no PID file at {path}"
            raise click.ClickException(message)
        case Stale(path=path):
            message = f"no bridge runs: {path} was left by a bridge that has ended"
            raise click.ClickException(message)
        case Unnamed():
            message = "the bridge is still starting: try again in a moment"
            raise click.ClickException(message)
        case _:
            assert_never(found)
