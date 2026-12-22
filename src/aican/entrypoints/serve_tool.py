import sys
from argparse import ArgumentParser, Namespace
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Final

import anyio
from aican_kernel.discovery import version_of
from aican_tool_server import ports
from aican_tool_server.discovery import tool_server_adapter

from aican.configuration.sections import load_settings
from aican.configuration.settings import default_config_file
from aican.entrypoints.adapters import adapter_of, context_of, section_of
from aican.entrypoints.control.orders import Calling
from aican.entrypoints.control.relay import through
from aican.entrypoints.control.tool_calls import TOOL_CALLS, opened_tool_calls, tool_calls_of
from aican.entrypoints.control.tool_launch import opened_launchers, runnable_with
from aican.entrypoints.control.tools import accepted_commands, declared_tool
from aican.entrypoints.lifecycle import Draining, published, switched, unheard
from aican.entrypoints.speaking.tool_sound import entry_of, sound_output
from aican.features.control.abilities.serve_tools.implementation.one_instance import OneInstance
from aican.features.control.abilities.serve_tools.implementation.serve_tools import Runners, ServedTool
from aican.features.control.domain.calls import environment_for

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.discovery import Unfit, Unknown

    from aican.configuration.settings import Settings, ToolServerSettings
    from aican.features.control.domain.sheet import Command
    from aican.features.control.domain.tool import Tool

    type Find = Callable[[str], ports.ToolServerAdapter | Unknown | Unfit]

TOOL_SERVER: Final = "tool_server"
STDIN: Final = 0


def _presented(command: Command) -> ports.Command:
    hints = command.hints
    return ports.Command(
        name=command.name,
        title=command.title,
        description=command.description,
        parameters=command.input_schema,
        hints=ports.Hints(
            read_only=hints.read_only,
            destructive=hints.destructive,
            idempotent=hints.idempotent,
            open_world=hints.open_world,
        ),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCatalogue:
    tool: ServedTool

    @property
    def alias(self) -> str:
        return self.tool.alias

    @property
    def version(self) -> str:
        return version_of("aican")

    @property
    def instructions(self) -> str:
        return (
            f"The commands of {self.alias} the user accepted in the terminal before this session, drawn up from the "
            "machine-readable descriptions the application publishes; nothing else of the machine is reachable here."
        )

    def commands(self) -> tuple[ports.Command, ...]:
        return tuple(map(_presented, self.tool.commands))

    async def call(self, name: str, arguments: Mapping[str, object], /) -> ports.Answer:
        answer = await self.tool.call(name, arguments)
        return ports.Answer(text=answer.text, failed=answer.failed)


@asynccontextmanager
async def catalogue_for(settings: Settings, tool: Tool) -> AsyncGenerator[ToolCatalogue]:
    environment = environment_for(sound_output(settings.tool_sound, entry_of(settings.tools, tool.alias)))
    runnable = runnable_with(tool_calls_of(settings.tool_calls).values(), settings.tool_launch)
    commands = accepted_commands(settings.command_sheets, tool, runnable)
    actions = tuple(command.action for command in commands)
    async with (
        switched(
            opened_tool_calls(settings.tool_calls, actions, unheard),
            Draining(port=TOOL_CALLS, after=settings.drain_after),
        ) as calls,
        opened_launchers(settings.tool_launch, environment, unheard) as launchers,
    ):
        calling = Calling(calls)
        runners = Runners(
            calls=calling,
            launchers=launchers,
            instance=OneInstance(
                alias=tool.alias,
                actions=actions,
                application=calling,
            ),
        )
        yield ToolCatalogue(tool=ServedTool(alias=tool.alias, commands=commands, runners=runners))


def opened_tool_server(settings: ToolServerSettings, find: Find) -> AbstractAsyncContextManager[ports.ToolServer]:
    adapter = adapter_of(find, settings, "tool server")
    return published(
        TOOL_SERVER,
        adapter.opened(section_of(settings), context_of(TOOL_SERVER, unheard, partial(section_of, settings))),
        unheard,
    )


class ServeToolOptions(Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.config: Path = default_config_file()
        self.alias: str = ""
        self.through: Path | None = None


def serve_tool_options(arguments: list[str] | None) -> ServeToolOptions:
    parser = ArgumentParser(
        description="Serve the assistant the commands of an accepted tool that the bridge runs itself."
    )
    _ = parser.add_argument("--config", type=Path, help="the TOML settings file")
    served = parser.add_mutually_exclusive_group(required=True)
    _ = served.add_argument("--alias", help="the declared tool whose accepted commands are served")
    _ = served.add_argument("--through", type=Path, help="the socket where the running bridge serves the tool")
    return parser.parse_args(arguments, namespace=ServeToolOptions())


async def _serve(arguments: list[str] | None, find: Find, incoming: int) -> None:
    options = serve_tool_options(arguments)
    if options.through is not None:
        await through(options.through, incoming, sys.stdout.buffer)
        return
    settings = load_settings(options.config)
    tool = declared_tool(settings, options.alias)
    if tool is None:
        sys.exit(f"not declared in [[tools]]: {options.alias}")
    if not tool.served:
        sys.exit(f"{tool.alias} is not served by the bridge: nothing it declares says how its commands are run")
    async with (
        catalogue_for(settings, tool) as catalogue,
        opened_tool_server(settings.tool_server, find) as server,
    ):
        await server.serve(catalogue)


def main(arguments: list[str] | None = None, *, find: Find = tool_server_adapter, incoming: int = STDIN) -> None:
    anyio.run(_serve, arguments, find, incoming)
