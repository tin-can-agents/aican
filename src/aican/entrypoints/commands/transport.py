from typing import TYPE_CHECKING, assert_never, cast

import anyio
import click
from aican_local_control.choices import AlreadyOn, Disallowed, KeptOn, SwitchedTo
from aican_local_control.ports import Unreached

from aican.configuration.sections import environment
from aican.configuration.settings_file import ADAPTER, TRANSPORT, transport_written
from aican.entrypoints.control.orders import transport_chosen
from aican.entrypoints.control.tools import loaded
from aican.libraries.console.console import console, said

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from aican_local_control.choices import TransportChoice

    from aican.libraries.console.invocation import Invocation


def _answered(name: str, answer: TransportChoice | Unreached) -> str:
    match answer:
        case SwitchedTo(transport=transport):
            return f"the bridge now uses the transport {transport}, until the session ends"
        case AlreadyOn(transport=transport):
            return f"the bridge already uses the transport {transport}, and keeps it until the session ends"
        case KeptOn(reason=reason) | Disallowed(reason=reason):
            raise click.ClickException(reason)
        case Unreached(reason=reason):
            message = f"the bridge cannot be asked to use the transport {name}: {reason}"
            raise click.ClickException(message)
        case _:
            assert_never(answer)


def _kept_in(config: Path, name: str, answer: TransportChoice | Unreached) -> str:
    match answer:
        case SwitchedTo(transport=transport):
            return f"the bridge now uses the transport {transport}, and {config} names it from now on"
        case AlreadyOn(transport=transport):
            return f"the bridge already uses the transport {transport}, and {config} names it from now on"
        case Unreached(reason=reason):
            return (
                f"{config} names the transport {name} from now on, which the bridge takes when it next reads its "
                f"settings; no running bridge was switched: {reason}"
            )
        case KeptOn(reason=reason) | Disallowed(reason=reason):
            raise click.ClickException(reason)
        case _:
            assert_never(answer)


def _set_by_the_environment() -> bool:
    return ADAPTER in cast("Mapping[str, object]", environment().get(TRANSPORT, {}))


def _written(config: Path, name: str) -> None:
    try:
        transport_written(config, name)
    except OSError as error:
        message = f"{config} cannot be written, so it still names the transport it named: {error}"
        raise click.ClickException(message) from error


@click.command(
    help=(
        "Have the running bridge use another transport until the session ends, as if [transport] adapter named "
        "it, without writing it to the settings file. Fails when no voice session runs, or while the bridge sleeps. "
        "With --permanent, the transport is also written to [transport] adapter of the settings file, once the "
        "running bridge has switched to it, or at once when no bridge answers, sleeping or stopped; unlike the "
        "--permanent of firewalld, it applies now too, not only from the next start."
    ),
    epilog="NAME: the transport to use, one of those [transport] allowed lists.",
)
@click.argument("name")
@click.option(
    "--permanent",
    is_flag=True,
    help=(
        "Also write the transport to [transport] adapter of the settings file, keeping its comments and layout, "
        "so that every next session takes it. Refused while AICAN_TRANSPORT__ADAPTER is set, which wins over the file."
    ),
)
@click.pass_obj
def use(invocation: Invocation, name: str, *, permanent: bool) -> None:
    settings = loaded(invocation.config)
    allowed = settings.transport.allowed
    if name not in allowed:
        message = f"the transport {name} is not allowed: allowed are {', '.join(allowed)}"
        raise click.UsageError(message)
    if permanent and _set_by_the_environment():
        message = (
            "--permanent writes the settings file, but AICAN_TRANSPORT__ADAPTER is set and wins over the file at "
            "every start and reload, so what it writes would never apply: unset the variable where it is set, or "
            "choose for the session only"
        )
        raise click.UsageError(message)
    try:
        answer = anyio.run(transport_chosen, settings.local_control, name)
    except OSError as error:
        message = f"the session bus cannot be reached: {error}"
        raise click.ClickException(message) from error
    if not permanent:
        said([_answered(name, answer)], console())
        return
    sentence = _kept_in(invocation.config, name, answer)
    _written(invocation.config, name)
    said([sentence], console())


@click.command(
    "list",
    help="List the transports [transport] allowed names in the settings file, the one adapter names marked default.",
)
@click.pass_obj
def listed(invocation: Invocation) -> None:
    roles = loaded(invocation.config).transport.named()
    said([f"{name} (default)" if role == "adapter" else name for name, role in roles.items()], console())
