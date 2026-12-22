from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, assert_never

from aican_tool_description import tools
from aican_tool_description.commands import Listed, Unlisted

from aican.configuration.declarations import declared_keys, described_by
from aican.entrypoints.adapters import context_of, table_of
from aican.entrypoints.lifecycle import published
from aican.features.control.domain.documents import Publications, Unreadable
from aican.features.control.domain.sheet import Command, Hints, failed, listed
from aican.features.control.domain.tool import Server, Tool

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping

    from aican_kernel.adapter import Publish
    from aican_tool_description import commands, ports

    from aican.configuration.settings import CommandSheetsSettings, ToolSettings
    from aican.features.control.domain.sheet import Attempt

TOOL_DESCRIPTION: Final = "tool_description"


def tool_of(settings: ToolSettings, adapters: Mapping[str, ports.ToolDescriptionAdapter]) -> Tool:
    declared = declared_keys(settings.read_by_sources(), adapters)
    tool = tools.Tool(alias=settings.alias, command=settings.command, declared=declared)
    found = [adapter.presented(tool) for adapter in adapters.values()]
    presented = [each for each in found if each is not None]
    drawings = [each.drawing for each in presented]
    accesses = [adapter.access(tool) for adapter in adapters.values()]
    served = [each for each in accesses if isinstance(each, tools.ServedByTheBridge)]
    server = next((each for each in accesses if isinstance(each, tools.Server)), None)
    return Tool(
        alias=tool.alias,
        command=tool.command,
        declared=declared,
        ways=tuple(way for each in presented for way in each.ways),
        drawing=None if not drawings or None in drawings else drawings[0],
        server=None if server is None else Server(command=server.command, args=server.args),
        served=bool(served),
        variables=tuple(variable for each in served for variable in each.variables),
    )


def _described(tool: Tool) -> tools.Tool:
    return tools.Tool(alias=tool.alias, command=tool.command, declared=tool.declared)


def _command(command: commands.Command) -> Command:
    hints = command.hints
    return Command(
        name=command.name,
        title=command.title,
        description=command.description,
        input_schema=command.parameters,
        hints=Hints(
            read_only=hints.read_only,
            destructive=hints.destructive,
            idempotent=hints.idempotent,
            open_world=hints.open_world,
        ),
        action=command.action,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Source:
    description: ports.ToolDescription

    async def commands(self, tool: Tool, /) -> Attempt:
        listing = await self.description.commands(_described(tool))
        match listing:
            case Listed(source=source, commands=commands, note=note):
                return listed(source, map(_command, commands), note)
            case Unlisted(source=source, reason=reason):
                return failed(source, reason)
            case _:
                assert_never(listing)

    async def publications(self, tool: Tool, /) -> Publications | Unreadable:
        published = await self.description.publications(_described(tool))
        match published:
            case tools.Unreadable(reason=reason):
                return Unreadable(reason=reason)
            case tools.Publications(programs=programs, documents=documents):
                return Publications(programs=programs, documents=documents)
            case _:
                assert_never(published)


@asynccontextmanager
async def opened_sources(settings: CommandSheetsSettings, publish: Publish) -> AsyncGenerator[dict[str, Source]]:
    async with AsyncExitStack() as stack:

        async def opened(name: str, adapter: ports.ToolDescriptionAdapter) -> Source:
            opening = adapter.opened(
                table_of(settings, name), context_of(TOOL_DESCRIPTION, publish, partial(table_of, settings, name))
            )
            description = await stack.enter_async_context(published(TOOL_DESCRIPTION, opening, publish))
            return Source(description=description)

        yield {name: await opened(name, adapter) for name, adapter in described_by(settings.sources).items()}
