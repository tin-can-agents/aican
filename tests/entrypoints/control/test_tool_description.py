from dataclasses import dataclass, field
from typing import Final

import pytest
from aican_kernel.events import Event, Ready, Starting, Stopped
from aican_tool_description import commands, tools

from aican.configuration.declarations import described_by
from aican.configuration.settings import CommandSheetsSettings, ToolSettings
from aican.entrypoints.control.tool_description import Source, opened_sources, tool_of
from aican.features.control.domain.documents import Publications, Unreadable
from aican.features.control.domain.sheet import Attempt, Command, Hints
from aican.features.control.domain.tool import Server, Tool

pytestmark = pytest.mark.anyio

GH: Final = Tool(
    alias="gh", command="gh", declared={"key": 1}, ways=(), drawing=None, server=None, served=False, variables=()
)
PR: Final = commands.Command(
    name="pr",
    title="Pull requests",
    description="Manage them",
    parameters={"type": "object"},
    hints=commands.Hints(read_only=True, destructive=None, idempotent=None, open_world=False),
    action={"kind": "argv"},
)


@dataclass(slots=True)
class Description:
    listing: commands.Listing
    published: tools.Publications | tools.Unreadable
    asked: list[tools.Tool] = field(default_factory=list[tools.Tool])

    async def commands(self, tool: tools.Tool, /) -> commands.Listing:
        self.asked.append(tool)
        return self.listing

    async def publications(self, tool: tools.Tool, /) -> tools.Publications | tools.Unreadable:
        self.asked.append(tool)
        return self.published


NOTHING: Final = tools.Publications(programs={}, documents={})


def listing(answer: commands.Listing) -> Description:
    return Description(listing=answer, published=NOTHING)


async def test_the_commands_a_source_lists_are_those_of_its_attempt() -> None:
    source = Source(description=listing(commands.Listed(source="cobra", commands=(PR,), note="no launch")))
    assert await source.commands(GH) == Attempt(
        source="cobra",
        outcome="1 command, no launch",
        commands=(
            Command(
                name="pr",
                title="Pull requests",
                description="Manage them",
                input_schema={"type": "object"},
                hints=Hints(read_only=True, destructive=None, idempotent=None, open_world=False),
                action={"kind": "argv"},
            ),
        ),
    )


async def test_a_source_that_lists_nothing_says_why() -> None:
    source = Source(description=listing(commands.Unlisted(source="cobra", reason="not built with cobra")))
    assert await source.commands(GH) == Attempt(source="cobra", outcome="not built with cobra", commands=())


async def test_a_source_is_handed_the_tool_as_declared() -> None:
    description = listing(commands.Unlisted(source="cobra", reason="no"))
    _ = await Source(description=description).commands(GH)
    _ = await Source(description=description).publications(GH)
    assert description.asked == [tools.Tool(alias="gh", command="gh", declared={"key": 1})] * 2


async def test_what_a_source_publishes_is_kept() -> None:
    published = tools.Publications(programs={"mcp": "chrono"}, documents={"description": (b"one",)})
    source = Source(description=Description(listing=commands.Unlisted(source="a", reason="b"), published=published))
    assert await source.publications(GH) == Publications(
        programs={"mcp": "chrono"}, documents={"description": (b"one",)}
    )


async def test_what_a_source_cannot_read_is_told() -> None:
    unread = tools.Unreadable(reason="refused")
    source = Source(description=Description(listing=commands.Unlisted(source="a", reason="b"), published=unread))
    assert await source.publications(GH) == Unreadable(reason="refused")


@dataclass(slots=True)
class Published:
    events: list[Event] = field(default_factory=list[Event])

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)


async def test_every_installed_source_is_opened_those_the_settings_list_first() -> None:
    published = Published()
    async with opened_sources(CommandSheetsSettings(sources=("cobra",)), published) as sources:
        names = list(sources)
    assert names == ["cobra", "argcomplete", "dbus", "mcp", "openapi"]
    assert {type(event) for event in published.events} == {Starting, Ready, Stopped}


def declared(**keys: object) -> Tool:
    settings = ToolSettings.model_validate({"alias": "VLC", **keys})
    return tool_of(settings, described_by(CommandSheetsSettings().sources))


def test_a_tool_with_a_server_of_its_own_is_reached_through_it() -> None:
    chrono = declared(mcp={"command": "chrono", "args": ["serve"]}, dbus="org.example.Chrono")
    assert (chrono.server, chrono.served) == (Server(command="chrono", args=("serve",)), True)


def test_a_tool_of_the_session_bus_is_served_by_the_bridge() -> None:
    vlc = declared(dbus="org.mpris.MediaPlayer2.vlc")
    assert (vlc.server, vlc.served) == (None, True)


def test_a_tool_with_only_a_command_is_not_reached() -> None:
    gh = declared(command="gh")
    assert (gh.server, gh.served, gh.ways, gh.drawing) == (None, False, (), None)


def test_a_tool_keeps_what_every_source_reads_of_its_declaration() -> None:
    assert declared(mcp={"command": "chrono"}, dbus="org.example.Chrono").declared == {
        "mcp": {"command": "chrono", "args": []},
        "dbus": "org.example.Chrono",
    }


def test_a_tool_is_presented_in_the_words_of_its_sources() -> None:
    chrono = declared(mcp={"command": "chrono"}, dbus="org.example.Chrono")
    assert (chrono.ways, chrono.drawing) == (
        ("the MCP server chrono", "the D-Bus name org.example.Chrono"),
        None,
    )


def test_a_tool_no_source_runs_says_how_its_sheet_is_drawn() -> None:
    assert declared(dbus="org.example.Chrono").drawing == "from its D-Bus introspection, without starting it"


WEATHER: Final = {
    "description": "/weather.json",
    "address": "https://api.example.org",
    "operations": ["GET /forecast"],
    "secret": {"scheme": "Key", "variable": "WEATHER_KEY"},
}


def test_a_tool_tells_the_variables_the_bridge_serves_it_with() -> None:
    declared = ToolSettings.model_validate({"alias": "weather", "openapi": WEATHER})
    tool = tool_of(declared, described_by(("openapi",)))
    assert (tool.served, tool.variables) == (True, ("WEATHER_KEY",))
