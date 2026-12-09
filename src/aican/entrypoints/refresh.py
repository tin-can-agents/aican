from typing import TYPE_CHECKING, Final

import anyio
import click

from aican.entrypoints.tools import authorization, chosen_tools, declared_tools, loaded
from aican.features.control.abilities.authorize_tools.implementation.authorize_tools import (
    Authorization,
    recheck,
)
from aican.features.control.abilities.authorize_tools.implementation.terminal_consent import Given, consent_of
from aican.libraries.console.console import console, said

if TYPE_CHECKING:
    from aican.features.control.abilities.authorize_tools.domain.ports import Consent
    from aican.features.control.domain.tool import Tool
    from aican.libraries.console.invocation import Invocation

NAMES_HELP: Final = "NAMES are the aliases of accepted tools, as in [[tools]]; without any, every accepted tool."


async def _rechecked(tools: tuple[Tool, ...], ports: Authorization) -> tuple[str, ...]:
    return tuple([await recheck(tool, ports) for tool in tools])


def _consent(invocation: Invocation, *, accept_new: bool, refuse_new: bool) -> Consent:
    if accept_new and refuse_new:
        message = "--accept-new and --refuse-new cannot be given together"
        raise click.UsageError(message)
    if accept_new:
        return Given(decision="accepted")
    if refuse_new:
        return Given(decision="refused")
    return consent_of(invocation.terminal.incoming, invocation.terminal.outgoing)


@click.command(
    help=(
        "Draw up again the command sheet of each accepted tool from its standard sources, with no language model. "
        "A new or changed command is asked about in a terminal; without one, and without --accept-new or "
        "--refuse-new, nothing is allowed and the tool is out of reach until it is accepted again."
    ),
    epilog=NAMES_HELP,
)
@click.argument("names", nargs=-1)
@click.option("--accept-new", is_flag=True, help="Accept the new or changed commands of a tool without asking.")
@click.option(
    "--refuse-new", is_flag=True, help="Refuse the new or changed commands of a tool, and so the tool, without asking."
)
@click.pass_obj
def refresh(invocation: Invocation, names: tuple[str, ...], *, accept_new: bool, refuse_new: bool) -> None:
    consent = _consent(invocation, accept_new=accept_new, refuse_new=refuse_new)
    settings = loaded(invocation.config)
    tools = chosen_tools(settings, names) or declared_tools(settings)
    said(anyio.run(_rechecked, tools, authorization(settings.command_sheets, consent)), console())
