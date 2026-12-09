import sys
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import anyio

from aican.configuration.sections import load_settings
from aican.entrypoints.arguments import serve_tool_options
from aican.entrypoints.lifecycle import Draining, switched
from aican.entrypoints.orders import TOOL_CALLS, Calling, opened_tool_calls
from aican.entrypoints.tool_sound import entry_of, sound_output
from aican.entrypoints.tools import accepted_commands, declared_tool
from aican.features.control.abilities.serve_tools.implementation.bus_names import BusNames
from aican.features.control.abilities.serve_tools.implementation.gio_launch import GioLaunch
from aican.features.control.abilities.serve_tools.implementation.one_instance import OneInstance
from aican.features.control.abilities.serve_tools.implementation.program_start import ProgramStart
from aican.features.control.abilities.serve_tools.implementation.tool_server import (
    Runners,
    serve_over_stdio,
    tool_server,
)
from aican.features.control.domain.calls import environment_for

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.events import Event
    from mcp.server.lowlevel.server import Server


async def _unheard(_event: Event, /) -> None:
    return None


@asynccontextmanager
async def server_for(arguments: list[str] | None) -> AsyncGenerator[Server[object]]:
    options = serve_tool_options(arguments)
    settings = load_settings(options.config)
    tool = declared_tool(settings, options.alias)
    if tool is None:
        sys.exit(f"not declared in [[tools]]: {options.alias}")
    if tool.dbus is None:
        sys.exit(f"{tool.alias} has no dbus name: aican-serve-tool serves only an application on D-Bus")
    timeout = settings.command_sheets.dbus.timeout
    environment = environment_for(sound_output(settings.tool_sound, entry_of(settings.tools, tool.alias)))
    commands = accepted_commands(settings.command_sheets, tool)
    async with switched(
        opened_tool_calls(settings.tool_calls, timeout, _unheard),
        Draining(port=TOOL_CALLS, after=settings.drain_after),
    ) as calls:
        bus = Calling(calls)
        yield tool_server(
            name=tool.alias,
            alias=tool.alias,
            commands=commands,
            runners=Runners(
                bus=bus,
                launcher=GioLaunch(timeout=timeout, environment=environment),
                starter=ProgramStart(timeout=timeout, environment=environment),
                instance=OneInstance(
                    alias=tool.alias,
                    name=tool.dbus,
                    actions=tuple(command.action for command in commands),
                    names=BusNames(timeout=timeout),
                    bus=bus,
                ),
            ),
        )


async def _serve(
    arguments: list[str] | None, stdin: anyio.AsyncFile[str] | None, stdout: anyio.AsyncFile[str] | None
) -> None:
    async with server_for(arguments) as server:
        await serve_over_stdio(server, stdin=stdin, stdout=stdout)


def main(
    arguments: list[str] | None = None,
    *,
    stdin: anyio.AsyncFile[str] | None = None,
    stdout: anyio.AsyncFile[str] | None = None,
) -> None:
    anyio.run(_serve, arguments, stdin, stdout)
