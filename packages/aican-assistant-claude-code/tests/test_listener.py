import socket
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import anyio
import pytest
from aican_assistant.ports import (
    Activity,
    ToolCall,
    ToolCallCompleted,
    ToolCallUpdate,
    TurnEnded,
    TurnStarted,
)
from aican_assistant.ports import Task as Agent
from aican_assistant_claude_code.activity import (
    AgentActed,
    AgentFinished,
    AgentStarted,
    Busy,
    Idle,
    News,
    Task,
    tell_bridge,
)
from aican_assistant_claude_code.listener import activity_of, listen_to_claude
from anyio.streams.memory import MemoryObjectReceiveStream

SEARCH_TASK = Task(id="a1", type="subagent", description="Search the notes", agent_type="x")
MORNING = datetime(2026, 11, 15, 9, 0, tzinfo=UTC)
SHELL_TASK = Task(id="b1", type="shell", description="tail logs", agent_type="x")
AGENT = Agent(id="a1", description="Search the notes", kind="x")


def test_a_prompt_submitted_starts_a_turn() -> None:
    assert activity_of(Busy()) == TurnStarted()


def test_a_stop_with_background_tasks_ends_the_turn_with_work_left_and_its_agents() -> None:
    assert activity_of(Busy(tasks=(SEARCH_TASK,))) == TurnEnded(working=True, agents=(AGENT,))


def test_a_task_that_is_not_an_agent_keeps_working_without_being_an_agent() -> None:
    assert activity_of(Busy(tasks=(SHELL_TASK,))) == TurnEnded(working=True, agents=())


def test_a_stop_with_nothing_in_the_background_ends_the_turn_with_no_agent() -> None:
    assert activity_of(Idle(tasks=())) == TurnEnded(agents=(), working=False)


def test_a_stop_without_the_task_list_ends_the_turn_without_telling_the_agents() -> None:
    assert activity_of(Idle()) == TurnEnded(working=False, agents=None)


def test_an_agent_started_is_a_tool_call_titled_with_its_type() -> None:
    assert activity_of(AgentStarted(agent_id="a1", agent_type="Explore")) == ToolCall(
        tool_call_id="a1", title="Explore"
    )


def test_an_agents_action_updates_its_tool_call_with_the_moment() -> None:
    acted = AgentActed(agent_id="a1", action="Read board.py", at=MORNING)
    assert activity_of(acted) == ToolCallUpdate(tool_call_id="a1", title="Read board.py", at=MORNING)


def test_an_agent_finished_completes_its_tool_call_with_its_last_message_and_the_agents_left() -> None:
    finished = AgentFinished(agent_id="a1", last_message="Found it.", tasks=(SEARCH_TASK,))
    assert activity_of(finished) == ToolCallCompleted(tool_call_id="a1", content="Found it.", agents=(AGENT,))


def test_an_agent_finished_without_the_task_list_tells_no_agents() -> None:
    assert activity_of(AgentFinished(agent_id="a1")) == ToolCallCompleted(tool_call_id="a1", content="", agents=None)


def accepts(path: Path) -> bool:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
        try:
            probe.connect(str(path))
        except OSError:
            return False
    return True


async def accepting(path: Path) -> None:
    with anyio.fail_after(0.2):
        while not accepts(path):
            await anyio.lowlevel.checkpoint()


@asynccontextmanager
async def listening(path: Path) -> AsyncGenerator[MemoryObjectReceiveStream[Activity]]:
    heard_in, heard_out = anyio.create_memory_object_stream[Activity](10)
    async with heard_in, heard_out, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(listen_to_claude, path, heard_in.send)
        await accepting(path)
        yield heard_out
        tasks.cancel_scope.cancel()


def send_raw(path: Path, data: bytes) -> None:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.connect(str(path))
        connection.sendall(data)


async def heard_after(path: Path, *raw: bytes, news: News) -> Activity:
    async with listening(path) as heard:
        for data in raw:
            await anyio.to_thread.run_sync(send_raw, path, data)
        await anyio.to_thread.run_sync(tell_bridge, path, news)
        return await heard.receive()


@pytest.mark.anyio
async def test_the_bridge_hears_what_the_hook_tells(tmp_path: Path) -> None:
    assert await heard_after(tmp_path / "aican" / "activity.sock", news=Busy()) == TurnStarted()


@pytest.mark.anyio
async def test_the_bridge_hears_a_finished_agent_with_its_whole_last_message(tmp_path: Path) -> None:
    finished = AgentFinished(agent_id="a1", agent_type="general-purpose", last_message="Found it.\n" * 1000)
    assert await heard_after(tmp_path / "activity.sock", news=finished) == ToolCallCompleted(
        tool_call_id="a1", content="Found it.\n" * 1000, agents=None
    )


@pytest.mark.anyio
async def test_the_bridge_ignores_an_unknown_message(tmp_path: Path) -> None:
    assert await heard_after(tmp_path / "activity.sock", b'{"kind": "sleeping"}\n', news=Idle()) == TurnEnded(
        working=False, agents=None
    )


@pytest.mark.anyio
async def test_the_bridge_ignores_a_bare_word(tmp_path: Path) -> None:
    assert await heard_after(tmp_path / "activity.sock", b"busy\n", news=Idle()) == TurnEnded(
        working=False, agents=None
    )


@pytest.mark.anyio
async def test_the_bridge_ignores_a_connection_closed_without_a_message(tmp_path: Path) -> None:
    assert await heard_after(tmp_path / "activity.sock", b"", news=Idle()) == TurnEnded(working=False, agents=None)


@pytest.mark.anyio
async def test_a_socket_left_by_a_former_run_is_replaced(tmp_path: Path) -> None:
    path = tmp_path / "activity.sock"
    _ = path.write_text("stale", encoding="utf-8")
    assert await heard_after(path, news=Busy()) == TurnStarted()


@pytest.mark.anyio
async def test_the_bridge_logs_an_agent_started(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await heard_after(tmp_path / "activity.sock", news=AgentStarted(agent_id="a1", agent_type="Explore"))
    assert "agent a1 started, of type 'Explore'" in caplog.text


@pytest.mark.anyio
async def test_the_bridge_logs_an_agent_finished(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await heard_after(tmp_path / "activity.sock", news=AgentFinished(agent_id="a1", agent_type="Explore"))
    assert "agent a1 finished, of type 'Explore'" in caplog.text


@pytest.mark.anyio
async def test_the_bridge_hears_an_agents_action_with_its_moment(tmp_path: Path) -> None:
    acted = AgentActed(agent_id="a1", action="Watch the CI", at=MORNING)
    assert await heard_after(tmp_path / "activity.sock", news=acted) == ToolCallUpdate(
        tool_call_id="a1", title="Watch the CI", at=MORNING
    )


@pytest.mark.anyio
async def test_the_bridge_logs_an_agents_action(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await heard_after(
        tmp_path / "activity.sock", news=AgentActed(agent_id="a1", action="Read board.py", at=MORNING)
    )
    assert "agent a1 did 'Read board.py'" in caplog.text


@pytest.mark.anyio
async def test_the_bridge_logs_that_claude_is_busy(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await heard_after(tmp_path / "activity.sock", news=Busy())
    assert "Claude Code is busy" in caplog.text
