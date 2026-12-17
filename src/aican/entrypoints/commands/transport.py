from typing import TYPE_CHECKING, assert_never

import anyio
import click
from aican_local_control.choices import AlreadyOn, Disallowed, KeptOn, SwitchedTo
from aican_local_control.ports import Unreached

from aican.entrypoints.control.orders import transport_chosen
from aican.entrypoints.control.tools import loaded
from aican.libraries.console.console import console, said

if TYPE_CHECKING:
    from aican_local_control.choices import TransportChoice

    from aican.libraries.console.invocation import Invocation


def _answered(name: str, answer: TransportChoice | Unreached) -> str:
    match answer:
        case SwitchedTo(transport=transport):
            return f"the bridge now uses the transport {transport}, until the session ends"
        case AlreadyOn(transport=transport):
            return f"the bridge already uses the transport {transport}, and keeps it until the session ends"
        case KeptOn(reason=reason):
            raise click.ClickException(reason)
        case Disallowed(allowed=allowed):
            message = f"the transport {name} is refused: the running bridge allows only {', '.join(allowed)}"
            raise click.ClickException(message)
        case Unreached(reason=reason):
            message = f"the bridge cannot be asked to use the transport {name}: {reason}"
            raise click.ClickException(message)
        case _:
            assert_never(answer)


@click.command(
    help=(
        "Have the running bridge use another transport until the session ends, as if [transport] adapter named "
        "it, without writing it to the settings file. Fails when no voice session runs, or while the bridge sleeps."
    ),
    epilog="NAME: the transport to use, one of those [transport] allowed lists.",
)
@click.argument("name")
@click.pass_obj
def use(invocation: Invocation, name: str) -> None:
    settings = loaded(invocation.config)
    allowed = settings.transport.allowed
    if name not in allowed:
        message = f"the transport {name} is not allowed: allowed are {', '.join(allowed)}"
        raise click.UsageError(message)
    try:
        answer = anyio.run(transport_chosen, settings.local_control, name)
    except OSError as error:
        message = f"the session bus cannot be reached: {error}"
        raise click.ClickException(message) from error
    said([_answered(name, answer)], console())


@click.command(
    "list",
    help="List the transports [transport] allowed names in the settings file, the one adapter names marked default.",
)
@click.pass_obj
def listed(invocation: Invocation) -> None:
    roles = loaded(invocation.config).transport.named()
    said([f"{name} (default)" if role == "adapter" else name for name, role in roles.items()], console())
