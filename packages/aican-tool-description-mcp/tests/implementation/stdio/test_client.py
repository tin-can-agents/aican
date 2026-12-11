import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_tool_description.commands import NO_HINTS, Command, Hints, Listed, Listing, Unlisted
from aican_tool_description.tools import Publications, Server, Tool
from aican_tool_description_mcp.implementation.stdio.client import (
    Lister,
    StdioDescription,
    all_tools,
    command_of,
    listing,
)
from mcp import types as mcp_types

pytestmark = pytest.mark.anyio

PATIENCE: Final = 20.0
STOPWATCH: Final = """
from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

server = MCPServer("stopwatch")


@server.tool(title="Start the stopwatch", annotations=ToolAnnotations(destructive_hint=False, idempotent_hint=True))
def start() -> str:
    \"\"\"Start counting.\"\"\"
    return "started"


@server.tool()
def lap(label: str) -> str:
    return label


server.run()
"""
NOISY: Final = 'import sys\nprint("starting", file=sys.stderr)\n'
EMPTY_OBJECT: Final = {"type": "object"}
SERVER: Final = Server(command="chrono", args=("serve",))


def chrono(command: str, args: tuple[str, ...]) -> Tool:
    return Tool(alias="chrono", command=None, declared={"mcp": {"command": command, "args": list(args)}})


def commands_of(attempt: Listing) -> tuple[Command, ...]:
    return attempt.commands if isinstance(attempt, Listed) else ()


def reason_of(attempt: Listing) -> str:
    return attempt.reason if isinstance(attempt, Unlisted) else ""


def server(directory: Path, body: str) -> Tool:
    path = directory / "server.py"
    _ = path.write_text(body, encoding="utf-8")
    return chrono(sys.executable, (str(path),))


async def test_an_mcp_server_lists_its_tools_as_commands(tmp_path: Path) -> None:
    run = {"command": sys.executable, "args": [str(tmp_path / "server.py")]}
    attempt = await StdioDescription(timeout=PATIENCE, errlog=sys.stderr).commands(server(tmp_path, STOPWATCH))
    assert tuple((command.name, command.title, command.hints, command.action) for command in commands_of(attempt)) == (
        (
            "start",
            "Start the stopwatch",
            Hints(destructive=False, idempotent=True, read_only=None, open_world=None),
            {"kind": "mcp-tool", "name": "start", **run},
        ),
        ("lap", "lap", NO_HINTS, {"kind": "mcp-tool", "name": "lap", **run}),
    )


async def test_an_mcp_tool_keeps_its_description_and_input(tmp_path: Path) -> None:
    attempt = await StdioDescription(timeout=PATIENCE, errlog=sys.stderr).commands(server(tmp_path, STOPWATCH))
    lap = commands_of(attempt)[1]
    assert (commands_of(attempt)[0].description, lap.parameters["required"]) == ("Start counting.", ["label"])


async def test_a_server_that_exits_at_once_fails(tmp_path: Path) -> None:
    attempt = await StdioDescription(timeout=PATIENCE, errlog=sys.stderr).commands(
        server(tmp_path, "raise SystemExit(1)")
    )
    assert attempt == Unlisted(source="mcp", reason="server failed: Connection closed")


async def test_a_server_that_never_answers_fails_in_time(tmp_path: Path) -> None:
    with anyio.fail_after(PATIENCE):
        attempt = await StdioDescription(timeout=0.02, errlog=sys.stderr).commands(
            server(tmp_path, "import sys\nsys.stdin.read()")
        )
    assert attempt == Unlisted(source="mcp", reason="no answer in time")


async def test_what_a_server_writes_on_its_error_output_goes_to_the_given_log(tmp_path: Path) -> None:
    log = tmp_path / "errors.log"
    with log.open("w", encoding="utf-8") as errlog:
        _ = await StdioDescription(timeout=PATIENCE, errlog=errlog).commands(server(tmp_path, NOISY))
    assert log.read_text(encoding="utf-8") == "starting\n"


async def test_a_missing_server_fails(tmp_path: Path) -> None:
    tool = chrono(str(tmp_path / "missing"), ())
    attempt = await StdioDescription(timeout=PATIENCE, errlog=sys.stderr).commands(tool)
    assert reason_of(attempt).startswith("server failed: ")


async def test_a_tool_without_an_mcp_server_is_not_asked() -> None:
    assert await StdioDescription(timeout=PATIENCE, errlog=sys.stderr).commands(
        Tool(alias="gh", command="gh", declared={})
    ) == Unlisted(source="mcp", reason="no MCP server declared")


def test_a_tool_takes_its_title_from_its_annotations_when_it_has_no_title_of_its_own() -> None:
    tool = mcp_types.Tool(
        name="stop", input_schema=EMPTY_OBJECT, annotations=mcp_types.ToolAnnotations(title="Stop it")
    )
    assert command_of(tool, SERVER).title == "Stop it"


def test_a_tool_without_hints_has_none() -> None:
    assert command_of(mcp_types.Tool(name="stop", input_schema=EMPTY_OBJECT), SERVER) == Command(
        name="stop",
        title="stop",
        parameters=EMPTY_OBJECT,
        action={"kind": "mcp-tool", "name": "stop", "command": "chrono", "args": ["serve"]},
        description="",
        hints=NO_HINTS,
    )


def test_every_hint_of_a_tool_is_kept() -> None:
    annotations = mcp_types.ToolAnnotations(
        read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )
    tool = mcp_types.Tool(name="status", input_schema=EMPTY_OBJECT, annotations=annotations)
    assert command_of(tool, SERVER).hints == Hints(read_only=True, destructive=False, idempotent=True, open_world=False)


def tool(name: str) -> mcp_types.Tool:
    return mcp_types.Tool(name=name, input_schema=EMPTY_OBJECT)


@dataclass(slots=True)
class Pages:
    pages: Mapping[str | None, mcp_types.ListToolsResult]
    asked: list[str | None] = field(default_factory=list[str | None])

    async def list_tools(self, *, cursor: str | None = None) -> mcp_types.ListToolsResult:
        self.asked.append(cursor)
        return self.pages[cursor]


ENDLESS = Pages(
    {
        None: mcp_types.ListToolsResult(tools=[tool("again")], next_cursor="more"),
        "more": mcp_types.ListToolsResult(tools=[tool("again")], next_cursor="more"),
    }
)


async def test_every_page_of_tools_is_read() -> None:
    pages = Pages(
        {
            None: mcp_types.ListToolsResult(tools=[tool("start")], next_cursor="2"),
            "2": mcp_types.ListToolsResult(tools=[tool("stop")]),
        }
    )
    assert [each.name for each in await all_tools(pages)] == ["start", "stop"]


async def test_a_server_that_never_ends_its_pages_is_read_up_to_a_hundred_of_them() -> None:
    pages = Pages(ENDLESS.pages)
    _ = await all_tools(pages)
    assert len(pages.asked) == 100


@dataclass(frozen=True, slots=True)
class Failing:
    error: Exception

    async def __aenter__(self) -> Lister:
        raise self.error

    async def __aexit__(self, *_: object) -> None:
        return None


async def test_an_unexpected_error_is_not_taken_for_a_failing_server() -> None:
    error = ExceptionGroup("broken", [ValueError("not a failure of the server")])
    with pytest.raises(ExceptionGroup):
        _ = await listing(lambda: Failing(error))


async def test_the_first_failure_of_nested_groups_is_told() -> None:
    error = ExceptionGroup("outer", [ExceptionGroup("inner", [OSError("pipe closed")])])
    assert await listing(lambda: Failing(error)) == "server failed: pipe closed"


async def test_the_program_of_the_server_is_what_the_tool_publishes() -> None:
    publications = await StdioDescription(timeout=PATIENCE, errlog=sys.stderr).publications(chrono("chrono", ()))
    assert publications == Publications(programs={"mcp": "chrono"}, documents={})


async def test_a_tool_without_an_mcp_server_publishes_nothing() -> None:
    tool = Tool(alias="gh", command="gh", declared={})
    publications = await StdioDescription(timeout=PATIENCE, errlog=sys.stderr).publications(tool)
    assert publications == Publications(programs={}, documents={})
