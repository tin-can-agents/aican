from typing import TYPE_CHECKING, Final

import anyio
import click

from aican.entrypoints.control.tools import authorization, chosen_tools, declared_tools, ledger, loaded
from aican.features.control.abilities.authorize_tools.domain.authorization import state_of
from aican.features.control.abilities.authorize_tools.implementation.authorize_tools import recheck, reconsider, settle
from aican.features.control.abilities.authorize_tools.implementation.terminal_consent import (
    Given,
    TerminalConsent,
    consent_of,
)
from aican.libraries.console.console import console, said, tabled

if TYPE_CHECKING:
    from aican.configuration.settings import CommandSheetsSettings
    from aican.features.control.abilities.authorize_tools.domain.authorization import Decision
    from aican.features.control.abilities.authorize_tools.domain.ports import Consent
    from aican.features.control.domain.tool import Tool
    from aican.libraries.console.invocation import Invocation

NAMES_HELP: Final = (
    "NAMES are the aliases of declared tools, as in [[tools]]. Without any, each tool neither allowed nor refused "
    "is asked about, in a terminal only: without one, nothing is decided."
)
REFRESHED_HELP: Final = "NAMES are the aliases of accepted tools, as in [[tools]]; without any, every accepted tool."
NOTHING_DECIDED: Final = "no terminal to ask in, so nothing is decided: name the tools to decide about"


async def _reconsidered(tools: tuple[Tool, ...], settings: CommandSheetsSettings, consent: Consent) -> tuple[str, ...]:
    async with authorization(settings, consent) as ports:
        return tuple([await reconsider(tool, ports) for tool in tools])


async def _settled(tools: tuple[Tool, ...], settings: CommandSheetsSettings, consent: Consent) -> tuple[str, ...]:
    async with authorization(settings, consent) as ports:
        return await settle(tools, ports)


def _decided(invocation: Invocation, names: tuple[str, ...], decision: Decision) -> None:
    settings = loaded(invocation.config)
    terminal = invocation.terminal
    if names:
        given = Given(decision=decision)
        said(anyio.run(_reconsidered, chosen_tools(settings, names), settings.command_sheets, given), console())
        return
    if not terminal.incoming.isatty():
        _ = terminal.outgoing.write(f"{NOTHING_DECIDED}\n")
        return
    asked = TerminalConsent(incoming=terminal.incoming, outgoing=terminal.outgoing)
    said(anyio.run(_settled, declared_tools(settings), settings.command_sheets, asked), console())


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


async def _rechecked(tools: tuple[Tool, ...], settings: CommandSheetsSettings, consent: Consent) -> tuple[str, ...]:
    async with authorization(settings, consent) as ports:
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
    epilog=REFRESHED_HELP,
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
    said(anyio.run(_rechecked, tools, settings.command_sheets, consent), console())
