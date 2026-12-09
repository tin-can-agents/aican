import json
import logging
import socket
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import PurePath
from typing import TYPE_CHECKING, Final, Literal, assert_never, cast
from urllib.parse import urlsplit

from aican_assistant_claude_code.json_object import object_in, object_of, objects_in, text_in

if TYPE_CHECKING:
    from pathlib import Path

    from aican_assistant_claude_code.json_object import Fields

logger = logging.getLogger(__name__)

SEND_TIMEOUT: Final = 1.0
LONGEST_ACTION: Final = 120
AGENT_TASK: Final = "subagent"


@dataclass(frozen=True, slots=True, kw_only=True)
class Task:
    id: str = ""
    type: str = ""
    description: str = ""
    agent_type: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Busy:
    kind: Literal["busy"] = "busy"
    tasks: tuple[Task, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Idle:
    kind: Literal["idle"] = "idle"
    tasks: tuple[Task, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentStarted:
    kind: Literal["started"] = "started"
    agent_id: str
    agent_type: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentFinished:
    kind: Literal["finished"] = "finished"
    agent_id: str
    agent_type: str = ""
    last_message: str = ""
    tasks: tuple[Task, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentActed:
    kind: Literal["acted"] = "acted"
    agent_id: str
    action: str
    at: datetime


type News = Busy | Idle | AgentStarted | AgentFinished | AgentActed


def _task(fields: Fields) -> Task:
    return Task(
        id=text_in(fields, "id"),
        type=text_in(fields, "type"),
        description=text_in(fields, "description"),
        agent_type=text_in(fields, "agent_type"),
    )


def _tasks(fields: Fields, key: str) -> tuple[Task, ...] | None:
    found = objects_in(fields, key)
    return None if found is None else tuple(_task(task) for task in found)


def _detail(tool: str, fields: dict[str, str]) -> str:
    match tool:
        case "Read" | "Edit" | "Write":
            return PurePath(fields.get("file_path", "")).name
        case "WebFetch":
            return urlsplit(fields.get("url", "")).hostname or ""
        case "Agent" | "Task":
            return fields.get("description", "")
        case "WebSearch":
            return fields.get("query", "")
        case "Grep" | "Glob":
            return fields.get("pattern", "")
        case _:
            return ""


def _action(hook: Fields) -> str:
    tool = text_in(hook, "tool_name")
    fields = {key: value for key, value in object_in(hook, "tool_input").items() if isinstance(value, str)}
    detail = _detail(tool, fields)
    described = fields.get("description", "") if tool == "Bash" else ""
    said = described or (f"{tool} {detail}" if detail else tool)
    return " ".join(said.split())[:LONGEST_ACTION]


def _agent_news(hook: Fields, at: datetime) -> AgentStarted | AgentFinished | AgentActed | None:
    agent_id = text_in(hook, "agent_id")
    match text_in(hook, "hook_event_name"):
        case "SubagentStart":
            return AgentStarted(agent_id=agent_id, agent_type=text_in(hook, "agent_type"))
        case "PreToolUse":
            return AgentActed(agent_id=agent_id, action=_action(hook), at=at) if agent_id else None
        case _:
            return AgentFinished(
                agent_id=agent_id,
                agent_type=text_in(hook, "agent_type"),
                last_message=text_in(hook, "last_assistant_message"),
                tasks=_tasks(hook, "background_tasks"),
            )


def _stopped(tasks: tuple[Task, ...] | None) -> Busy | Idle:
    return Busy(tasks=tasks) if any(task.type == AGENT_TASK for task in tasks or ()) else Idle(tasks=tasks)


def news_of(event: str, *, at: datetime) -> News | None:
    try:
        hook = object_of(event)
    except ValueError:
        return None
    match text_in(hook, "hook_event_name"):
        case "UserPromptSubmit":
            return Busy()
        case "Stop":
            return _stopped(_tasks(hook, "background_tasks"))
        case "StopFailure" | "SessionEnd":
            return Idle()
        case "SubagentStart" | "SubagentStop" | "PreToolUse":
            return _agent_news(hook, at)
        case _:
            return None


def encoded(news: News) -> bytes:
    document = cast("dict[str, object]", asdict(news))
    match news:
        case AgentActed(at=at):
            return json.dumps({**document, "at": at.isoformat()}).encode()
        case _:
            return json.dumps(document).encode()


def _news(fields: Fields) -> News | None:
    match fields:
        case {"kind": "busy"}:
            return Busy(tasks=_tasks(fields, "tasks"))
        case {"kind": "idle"}:
            return Idle(tasks=_tasks(fields, "tasks"))
        case {"kind": "started", "agent_id": str() as agent_id}:
            return AgentStarted(agent_id=agent_id, agent_type=text_in(fields, "agent_type"))
        case {"kind": "finished", "agent_id": str() as agent_id}:
            return AgentFinished(
                agent_id=agent_id,
                agent_type=text_in(fields, "agent_type"),
                last_message=text_in(fields, "last_message"),
                tasks=_tasks(fields, "tasks"),
            )
        case {"kind": "acted", "agent_id": str() as agent_id, "action": str() as action, "at": str() as at}:
            return AgentActed(agent_id=agent_id, action=action, at=datetime.fromisoformat(at))
        case _:
            return None


def decoded(line: bytes) -> News | None:
    try:
        return _news(object_of(line))
    except ValueError:
        return None


def said(news: News) -> str:
    match news:
        case Busy() | Idle():
            return f"Claude Code is {news.kind}"
        case AgentStarted():
            return f"agent {news.agent_id} started, of type {news.agent_type!r}"
        case AgentFinished():
            return f"agent {news.agent_id} finished, of type {news.agent_type!r}"
        case AgentActed():
            return f"agent {news.agent_id} did {news.action!r}"
        case _:
            assert_never(news)


def tell_bridge(path: Path, news: News) -> None:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(SEND_TIMEOUT)
        try:
            connection.connect(str(path))
            connection.sendall(encoded(news) + b"\n")
        except OSError as error:
            logger.warning("the activity hook could not tell the bridge that %s: %s", said(news), error)
