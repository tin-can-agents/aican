import logging
from typing import TYPE_CHECKING, Final, assert_never

import anyio
from aican_assistant.ports import (
    Task,
    ToolCall,
    ToolCallCompleted,
    ToolCallUpdate,
    TurnEnded,
    TurnStarted,
)
from anyio.streams.buffered import BufferedByteReceiveStream
from pydantic import ValidationError

from aican_assistant_claude_code import activity

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

    from aican_assistant.ports import Activity
    from anyio.abc import SocketStream

logger = logging.getLogger(__name__)

LONGEST_LINE: Final = 1024 * 1024
AGENT_TASK: Final = activity.AGENT_TASK


def _agents(tasks: tuple[activity.Task, ...] | None) -> tuple[Task, ...] | None:
    if tasks is None:
        return None
    return tuple(
        Task(id=task.id, description=task.description, kind=task.agent_type)
        for task in tasks
        if task.type == AGENT_TASK
    )


def activity_of(news: activity.News) -> Activity:
    match news:
        case activity.Busy(tasks=None):
            return TurnStarted()
        case activity.Busy(tasks=tasks):
            return TurnEnded(working=True, agents=_agents(tasks))
        case activity.Idle(tasks=tasks):
            return TurnEnded(agents=_agents(tasks), working=False)
        case activity.AgentStarted(agent_id=agent_id, agent_type=agent_type):
            return ToolCall(tool_call_id=agent_id, title=agent_type)
        case activity.AgentActed(agent_id=agent_id, action=action, at=at):
            return ToolCallUpdate(tool_call_id=agent_id, title=action, at=at)
        case activity.AgentFinished(agent_id=agent_id, last_message=last_message, tasks=tasks):
            return ToolCallCompleted(tool_call_id=agent_id, content=last_message, agents=_agents(tasks))
        case _:
            assert_never(news)


async def _read_news(stream: SocketStream) -> activity.News | None:
    async with stream:
        try:
            line = await BufferedByteReceiveStream(stream).receive_until(b"\n", LONGEST_LINE)
        except anyio.EndOfStream, anyio.IncompleteRead, anyio.DelimiterNotFound:
            return None
    try:
        return activity.NEWS.validate_json(line)
    except ValidationError:
        return None


async def listen_to_claude(path: Path, heard: Callable[[Activity], Awaitable[None]]) -> None:
    await anyio.Path(path).parent.mkdir(parents=True, exist_ok=True)
    await anyio.Path(path).unlink(missing_ok=True)

    async def handle(stream: SocketStream) -> None:
        news = await _read_news(stream)
        if news is None:
            return
        logger.info("%s", activity.said(news))
        await heard(activity_of(news))

    async with await anyio.create_unix_listener(path) as listener:
        await listener.serve(handle)
