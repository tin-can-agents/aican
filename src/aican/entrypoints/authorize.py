from typing import TYPE_CHECKING, Final

import anyio
import click

from aican.entrypoints.tools import authorization, chosen_tools, declared_tools, ledger, loaded
from aican.features.control.abilities.authorize_tools.domain.authorization import state_of
from aican.features.control.abilities.authorize_tools.implementation.authorize_tools import (
    Authorization,
    reconsider,
    settle,
)
from aican.features.control.abilities.authorize_tools.implementation.terminal_consent import (
    Given,
    TerminalConsent,
)
from aican.libraries.console.console import console, said, tabled

if TYPE_CHECKING:
    from aican.features.control.abilities.authorize_tools.domain.authorization import Decision
    from aican.features.control.domain.tool import Tool
    from aican.libraries.console.invocation import Invocation

NAMES_HELP: Final = (
    "NAMES are the aliases of declared tools, as in [[tools]]. Without any, each tool neither allowed nor refused "
    "is asked about, in a terminal only: without one, nothing is decided."
)
NOTHING_DECIDED: Final = "no terminal to ask in, so nothing is decided: name the tools to decide about"


async def _reconsidered(tools: tuple[Tool, ...], ports: Authorization) -> tuple[str, ...]:
    return tuple([await reconsider(tool, ports) for tool in tools])


def _decided(invocation: Invocation, names: tuple[str, ...], decision: Decision) -> None:
    settings = loaded(invocation.config)
    terminal = invocation.terminal
    if names:
        ports = authorization(settings.command_sheets, Given(decision=decision))
        said(anyio.run(_reconsidered, chosen_tools(settings, names), ports), console())
        return
    if not terminal.incoming.isatty():
        _ = terminal.outgoing.write(f"{NOTHING_DECIDED}\n")
        return
    ports = authorization(
        settings.command_sheets, TerminalConsent(incoming=terminal.incoming, outgoing=terminal.outgoing)
    )
    said(anyio.run(settle, declared_tools(settings), ports), console())


@click.command(
    help="Allow the named tools, which the assistant and the bridge may then run, without asking.", epilog=NAMES_HELP
)
@click.argument("names", nargs=-1)
@click.pass_obj
def allow(invocation: Invocation, names: tuple[str, ...]) -> None:
    _decided(invocation, names, "accepted")


@click.command(help="Refuse the named tools, which are then never run, without asking.", epilog=NAMES_HELP)
@click.argument("names", nargs=-1)
@click.pass_obj
def deny(invocation: Invocation, names: tuple[str, ...]) -> None:
    _decided(invocation, names, "refused")


@click.command(name="list", help="List each declared tool and its state: allowed, refused or pending.")
@click.pass_obj
def listed(invocation: Invocation) -> None:
    settings = loaded(invocation.config)
    choices = ledger(settings.command_sheets).load()
    rows = [(tool.alias, state_of(tool, choices.get(tool.alias))) for tool in declared_tools(settings)]
    tabled(("tool", "state"), rows, console())
