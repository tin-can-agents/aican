import os
import signal
from typing import TYPE_CHECKING, assert_never

import click
from platformdirs import user_runtime_path
from rich.console import Console

from aican.configuration.settings import APP_NAME
from aican.libraries.pid_file.pid_file import Absent, Running, Stale, Unnamed, holder

if TYPE_CHECKING:
    from pathlib import Path


def pid_file() -> Path:
    return user_runtime_path(APP_NAME) / "bridge.pid"


def _refused(message: str) -> None:
    Console(stderr=True, highlight=False).print(message, markup=False, soft_wrap=True)
    raise SystemExit(1)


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
            Console(highlight=False).print(
                f"asked the bridge, process {pid}, to reload its settings; its log says what changed",
                markup=False,
                soft_wrap=True,
            )
        case Absent(path=path):
            _refused(f"no bridge runs: no PID file at {path}")
        case Stale(path=path):
            _refused(f"no bridge runs: {path} was left by a bridge that has ended")
        case Unnamed():
            _refused("the bridge is still starting: try again in a moment")
        case _:
            assert_never(found)
