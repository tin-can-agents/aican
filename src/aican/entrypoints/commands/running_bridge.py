import os
from typing import TYPE_CHECKING, assert_never

import click
from platformdirs import user_runtime_path

from aican.configuration.settings import APP_NAME
from aican.libraries.pid_file.pid_file import Absent, Running, Stale, Unnamed, holder
from aican.libraries.signals.signals import catches

if TYPE_CHECKING:
    from pathlib import Path
    from signal import Signals


def pid_file() -> Path:
    return user_runtime_path(APP_NAME) / "bridge.pid"


def signalled(number: Signals) -> int:
    found = holder(pid_file())
    match found:
        case Running(pid=pid) if catches(pid, number):
            os.kill(pid, number)
            return pid
        case Running(pid=pid):
            message = (
                f"the bridge, process {pid}, does not take this order: it ran before this version of Aican was "
                "installed, or is ending; start it again"
            )
            raise click.ClickException(message)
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
