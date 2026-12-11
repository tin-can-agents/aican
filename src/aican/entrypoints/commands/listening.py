from typing import TYPE_CHECKING

import anyio
import click

from aican.entrypoints.control.orders import listening_paused, listening_resumed
from aican.entrypoints.control.tools import loaded
from aican.libraries.console.console import console, said

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aican_local_control.ports import Unreached

    from aican.configuration.settings import LocalControlSettings
    from aican.libraries.console.invocation import Invocation


def _asked(
    invocation: Invocation, order: str, ask: Callable[[LocalControlSettings], Awaitable[Unreached | None]]
) -> None:
    settings = loaded(invocation.config)
    try:
        unreached = anyio.run(ask, settings.local_control)
    except OSError as error:
        message = f"the session bus cannot be reached: {error}"
        raise click.ClickException(message) from error
    if unreached is not None:
        message = f"the bridge cannot be asked to {order} the listening: {unreached.reason}"
        raise click.ClickException(message)
    said([f"asked the bridge to {order} the listening"], console())


@click.command(
    help=(
        "Have the bridge stop listening, as « pause listening » said aloud does: what you say reaches nobody, and "
        "what the agent has to say waits, until the listening is resumed. Does nothing when no call is taken."
    )
)
@click.pass_obj
def pause(invocation: Invocation) -> None:
    _asked(invocation, "pause", listening_paused)


@click.command(
    help=(
        "Have the bridge listen again after a pause, and say what waited. It brings no call back: aican session "
        "start does."
    )
)
@click.pass_obj
def resume(invocation: Invocation) -> None:
    _asked(invocation, "resume", listening_resumed)
