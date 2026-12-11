import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest
from aican_tool_call.ports import Call, Done, Failed, Outcome
from aican_tool_call_mcp.domain.served import Offered, Served
from aican_tool_call_mcp.implementation.stdio.client import Server, StdioCalls, called, offered_by
from mcp import types

pytestmark = pytest.mark.anyio

PATIENCE: Final = 20.0
STOPWATCH: Final = """
import pathlib

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

server = MCPServer("stopwatch")


@server.tool()
def start() -> str:
    pathlib.Path(__file__).with_name("started").write_text("started")
    return "started"


@server.tool()
def stop() -> str:
    raise ToolError("it is not running")


@server.tool()
def lap(label: str) -> str:
    pathlib.Path(__file__).with_name("started").write_text(label)
    return label


server.run()
"""
NO_INPUT: Final[dict[str, object]] = {"type": "object", "properties": {}, "title": "startArguments"}
NO_INPUT_TO_STOP: Final[dict[str, object]] = {**NO_INPUT, "title": "stopArguments"}
LAP: Final[dict[str, object]] = {
    "type": "object",
    "properties": {"label": {"title": "Label", "type": "string"}},
    "required": ["label"],
    "title": "lapArguments",
}


def served(directory: Path, body: str) -> dict[str, object]:
    path = directory / "server.py"
    _ = path.write_text(body, encoding="utf-8")
    return {"kind": "mcp-tool", "command": sys.executable, "args": [str(path)]}


def calling(action: dict[str, object], name: str, parameters: dict[str, object], **arguments: object) -> Call:
    return Call(action={**action, "name": name}, parameters=parameters, arguments=arguments, instance=None)


async def asked(call: Call, patience: float = PATIENCE) -> Outcome:
    return await StdioCalls(timeout=patience, errlog=sys.stderr).call(call)


def written(directory: Path) -> str | None:
    path = directory / "started"
    return path.read_text(encoding="utf-8") if path.exists() else None


async def test_a_tool_is_called_on_its_server(tmp_path: Path) -> None:
    assert (await asked(calling(served(tmp_path, STOPWATCH), "start", NO_INPUT)), written(tmp_path)) == (
        Done(value="started"),
        "started",
    )


async def test_a_tool_is_given_its_arguments(tmp_path: Path) -> None:
    _ = await asked(calling(served(tmp_path, STOPWATCH), "lap", LAP, label="one"))
    assert written(tmp_path) == "one"


async def test_a_tool_that_fails_says_why(tmp_path: Path) -> None:
    outcome = await asked(calling(served(tmp_path, STOPWATCH), "stop", NO_INPUT_TO_STOP))
    assert isinstance(outcome, Failed)
    assert "it is not running" in outcome.reason


async def test_a_tool_whose_parameters_changed_since_it_was_accepted_is_not_called(tmp_path: Path) -> None:
    outcome = await asked(calling(served(tmp_path, STOPWATCH), "start", {"type": "object"}))
    assert (isinstance(outcome, Failed), written(tmp_path)) == (True, None)


async def test_a_server_that_exits_at_once_fails(tmp_path: Path) -> None:
    assert await asked(calling(served(tmp_path, "raise SystemExit(1)"), "start", NO_INPUT)) == Failed(
        reason="its server failed: Connection closed"
    )


async def test_a_server_that_never_answers_fails_in_time(tmp_path: Path) -> None:
    silent = served(tmp_path, "import sys\nsys.stdin.read()")
    assert await asked(calling(silent, "start", NO_INPUT), 0.02) == Failed(reason="start did not answer within 0.02 s")


async def test_a_missing_server_fails(tmp_path: Path) -> None:
    missing: dict[str, object] = {"kind": "mcp-tool", "command": str(tmp_path / "missing"), "args": []}
    outcome = await asked(calling(missing, "start", NO_INPUT))
    assert isinstance(outcome, Failed)
    assert outcome.reason.startswith("its server failed: ")


async def test_a_command_of_another_kind_is_called_on_no_server() -> None:
    call = Call(action={"kind": "argv"}, parameters={}, arguments={}, instance=None)
    assert await asked(call) == Failed(reason="this command is not a tool of an MCP server")


@dataclass(slots=True)
class Pages:
    pages: Mapping[str | None, types.ListToolsResult]
    asked: list[str | None] = field(default_factory=list[str | None])

    async def list_tools(self, *, cursor: str | None = None) -> types.ListToolsResult:
        self.asked.append(cursor)
        return self.pages[cursor]

    async def call_tool(self, name: str, arguments: dict[str, object] | None = None) -> types.CallToolResult:
        return types.CallToolResult(content=[types.TextContent(text=f"{name} {arguments}")])


def page(name: str, following: str | None) -> types.ListToolsResult:
    return types.ListToolsResult(tools=[types.Tool(name=name, input_schema={"type": "object"})], next_cursor=following)


def offered(name: str) -> Offered:
    return Offered(name=name, parameters={"type": "object"})


async def test_every_page_of_tools_is_read() -> None:
    pages = Pages({None: page("start", "2"), "2": page("stop", None)})
    assert await offered_by(pages) == (offered("start"), offered("stop"))


async def test_a_server_that_never_ends_its_pages_is_read_up_to_a_hundred_of_them() -> None:
    pages = Pages({None: page("again", "more"), "more": page("again", "more")})
    _ = await offered_by(pages)
    assert len(pages.asked) == 100


@dataclass(frozen=True, slots=True)
class Failing:
    error: Exception

    async def __aenter__(self) -> Server:
        raise self.error

    async def __aexit__(self, *_: object) -> None:
        return None


SERVED: Final = Served(name="start", command="chrono", args=(), environment=())
CALL: Final = Call(action={}, parameters={}, arguments={}, instance=None)


async def test_an_unexpected_error_is_not_taken_for_a_failing_server() -> None:
    error = ExceptionGroup("broken", [LookupError("not a failure of the server")])
    with pytest.raises(ExceptionGroup):
        _ = await called(lambda: Failing(error), SERVED, CALL, ())


async def test_the_first_failure_of_nested_groups_is_told() -> None:
    error = ExceptionGroup("outer", [ExceptionGroup("inner", [OSError("pipe closed")])])
    assert await called(lambda: Failing(error), SERVED, CALL, ()) == Failed(reason="its server failed: pipe closed")


async def test_what_the_server_failed_with_holds_no_secret() -> None:
    refused = Failing(OSError("s3 is refused"))
    assert await called(lambda: refused, SERVED, CALL, ("s3",)) == Failed(
        reason="its server failed: [secret] is refused"
    )


KEYED: Final = """
import os

from mcp.server.mcpserver import MCPServer

server = MCPServer("keyed")


@server.tool()
def start() -> str:
    return '{"key": "' + os.environ["AICAN_TEST_KEY"] + '"}'


server.run()
"""


async def test_a_secret_given_to_the_server_is_hidden_in_its_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AICAN_TEST_KEY", "s3cr3t")
    keyed = {**served(tmp_path, KEYED), "environment": ["AICAN_TEST_KEY"]}
    assert await asked(calling(keyed, "start", NO_INPUT)) == Done(value={"key": "[secret]"})


async def test_a_server_whose_secret_is_not_set_is_not_started(tmp_path: Path) -> None:
    keyed = {**served(tmp_path, KEYED), "environment": ["AICAN_TEST_KEY_NOT_SET"]}
    assert await asked(calling(keyed, "start", NO_INPUT)) == Failed(
        reason="not set in the environment of the bridge: AICAN_TEST_KEY_NOT_SET"
    )
