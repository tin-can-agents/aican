from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import click

from aican.configuration.declarations import described_by
from aican.configuration.sections import Refused, report, validated
from aican.configuration.settings import read_config
from aican.entrypoints.control.relay import Relay
from aican.entrypoints.control.tool_description import opened_sources, tool_of
from aican.entrypoints.lifecycle import unheard
from aican.features.control.abilities.authorize_tools.domain.authorization import holds, reachable, signature, waiting
from aican.features.control.abilities.authorize_tools.implementation.authorize_tools import Authorization
from aican.features.control.abilities.authorize_tools.implementation.ledger_file import LedgerFile
from aican.features.control.abilities.authorize_tools.implementation.program_files import ProgramFiles
from aican.features.control.abilities.describe_tools.implementation.describe_tools import attempts_for, tried
from aican.features.control.abilities.describe_tools.implementation.sheet_directory import SheetDirectory
from aican.features.control.domain.sheet import sheet_of
from aican.features.control.implementation.sheet_document import StaleSheet, served_commands, stale_sheet

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Mapping, Sequence
    from pathlib import Path

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import CommandSheetsSettings, Settings
    from aican.entrypoints.control.relay import Launch
    from aican.features.control.abilities.authorize_tools.domain.authorization import Signature
    from aican.features.control.abilities.authorize_tools.domain.ports import Consent
    from aican.features.control.abilities.describe_tools.domain.ports import CommandSource
    from aican.features.control.domain.calls import Action
    from aican.features.control.domain.sheet import Attempt, Command, Sheet
    from aican.features.control.domain.tool import Tool

STATE_FILE: Final = "authorizations.state.json"
SERVE_TOOL: Final = "aican-serve-tool"


def loaded(config: Path) -> Settings:
    match validated(read_config(config)):
        case Refused() as refused:
            message = f"the settings of {config} are refused:\n{report(refused)}"
            raise click.ClickException(message)
        case settings:
            return settings


def declared_tools(settings: Settings) -> tuple[Tool, ...]:
    adapters = described_by(settings.command_sheets.sources)
    return tuple(tool_of(tool, adapters) for tool in settings.tools)


def declared_tool(settings: Settings, alias: str) -> Tool | None:
    return next((tool for tool in declared_tools(settings) if tool.alias == alias), None)


def chosen_tools(settings: Settings, aliases: Sequence[str]) -> tuple[Tool, ...]:
    declared = {tool.alias: tool for tool in declared_tools(settings)}
    unknown = [alias for alias in aliases if alias not in declared]
    if unknown:
        message = f"not declared in [[tools]]: {', '.join(unknown)}"
        raise click.UsageError(message)
    return tuple(declared[alias] for alias in aliases)


def ledger(settings: CommandSheetsSettings) -> LedgerFile:
    return LedgerFile(settings.directory / STATE_FILE)


def _sheet_document(settings: CommandSheetsSettings, alias: str) -> str | None:
    path = sheet_file(settings, alias)
    return path.read_text(encoding="utf-8") if path.is_file() else None


def accepted_commands(
    settings: CommandSheetsSettings, tool: Tool, runs: Callable[[Action], bool]
) -> tuple[Command, ...]:
    choice = ledger(settings).load().get(tool.alias)
    accepted = frozenset(choice.commands if choice is not None and holds(tool, choice) else ())

    def accepts(command: Command) -> bool:
        return signature(command.name, command.input_schema) in accepted and runs(command.action)

    return served_commands(_sheet_document(settings, tool.alias), accepts)


def accepted_tools(settings: CommandSheetsSettings, tools: Sequence[Tool]) -> tuple[Tool, ...]:
    return reachable(tools, ledger(settings).load())


def waiting_notice(settings: CommandSheetsSettings, tools: Sequence[Tool], language: LanguagePack) -> str:
    match waiting(tools, ledger(settings).load()):
        case ():
            return ""
        case (tool,):
            return language.waiting_tool.format(tool=tool.alias)
        case several:
            return language.waiting_tools.format(tools=", ".join(tool.alias for tool in several))


def stale_sheets(settings: CommandSheetsSettings, tools: Sequence[Tool]) -> tuple[StaleSheet, ...]:
    found = (stale_sheet(tool.alias, _sheet_document(settings, tool.alias)) for tool in accepted_tools(settings, tools))
    return tuple(stale for stale in found if stale is not None)


def stale_sheet_warning(stale: StaleSheet) -> str:
    return (
        f"the sheet of {stale.alias} cannot be read, so it serves no command: an earlier version of aican likely "
        f"drew it up; draw it up again with `aican tools refresh {stale.alias}`"
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class DrawnSheet:
    alias: str
    sheet: Sheet | None
    attempts: tuple[Attempt, ...]
    shelf: SheetDirectory

    @property
    def commands(self) -> tuple[Signature, ...]:
        listed = () if self.sheet is None else self.sheet.commands
        return tuple(signature(command.name, command.input_schema) for command in listed)

    @property
    def tried(self) -> str:
        return tried(self.attempts)

    def keep(self) -> str | None:
        if self.sheet is None:
            self.shelf.remove(self.alias)
            return None
        return self.shelf.put(self.sheet)


@dataclass(frozen=True, slots=True, kw_only=True)
class SourcedSheets:
    sources: tuple[CommandSource, ...]
    shelf: SheetDirectory

    async def draw_up(self, tool: Tool, /) -> DrawnSheet:
        attempts = await attempts_for(tool, self.sources)
        return DrawnSheet(alias=tool.alias, sheet=sheet_of(tool.alias, attempts), attempts=attempts, shelf=self.shelf)

    def remove(self, alias: str, /) -> None:
        self.shelf.remove(alias)


@asynccontextmanager
async def authorization(settings: CommandSheetsSettings, consent: Consent) -> AsyncGenerator[Authorization]:
    async with opened_sources(settings, unheard) as sources:
        tried_in_order = tuple(sources[name] for name in settings.sources)
        yield Authorization(
            consent=consent,
            sheets=SourcedSheets(sources=tried_in_order, shelf=SheetDirectory(settings.directory)),
            ledger=ledger(settings),
            programs=ProgramFiles(publishers=tuple(sources.values())),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Serving:
    scripts: Path
    config: Path
    sockets: Path

    @property
    def _command(self) -> str:
        return str(self.scripts / SERVE_TOOL)

    def by_the_agent(self, tool: Tool) -> Launch:
        return self._command, ("--config", str(self.config), "--alias", tool.alias)

    def through_the_bridge(self, socket: Path) -> Launch:
        return self._command, ("--through", str(socket))


def _needing_a_secret(accepted: Sequence[Tool], serving: Serving) -> dict[str, Path]:
    tools = (tool for tool in accepted if tool.server is None and tool.served and tool.variables)
    return {tool.alias: serving.sockets / f"{index}.sock" for index, tool in enumerate(tools)}


def relays(accepted: Sequence[Tool], serving: Serving) -> tuple[Relay, ...]:
    sockets = _needing_a_secret(accepted, serving)
    return tuple(
        Relay(socket=sockets[tool.alias], launch=serving.by_the_agent(tool))
        for tool in accepted
        if tool.alias in sockets
    )


def _server(tool: Tool, serving: Serving, sockets: Mapping[str, Path]) -> Launch:
    if tool.server is not None:
        return tool.server.command, tool.server.args
    socket = sockets.get(tool.alias)
    return serving.by_the_agent(tool) if socket is None else serving.through_the_bridge(socket)


def own_tool_servers(accepted: Sequence[Tool], serving: Serving) -> dict[str, Launch]:
    sockets = _needing_a_secret(accepted, serving)
    return {tool.alias: _server(tool, serving, sockets) for tool in accepted if tool.server is not None or tool.served}


def sheet_file(settings: CommandSheetsSettings, alias: str) -> Path:
    return settings.directory / f"{alias}.json"
