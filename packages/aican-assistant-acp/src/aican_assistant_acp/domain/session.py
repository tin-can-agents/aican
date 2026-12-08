from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, assert_never

from aican_assistant.ports import (
    AgentMessageChunk,
    ToolCall,
    ToolCallCompleted,
    ToolCallUpdate,
    TurnEnded,
    TurnStarted,
)

if TYPE_CHECKING:
    from datetime import datetime

    from aican_assistant.ports import Prompt, Update

ENDED: Final = frozenset({"completed", "failed"})


@dataclass(frozen=True, slots=True, kw_only=True)
class Session:
    running: int
    said: str


QUIET: Final = Session(running=0, said="")


@dataclass(frozen=True, slots=True, kw_only=True)
class Prompted:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Answered:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Said:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Told:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolStarted:
    tool_call_id: str
    title: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolChanged:
    tool_call_id: str
    title: str | None
    status: str | None
    content: str
    at: datetime


type Heard = Prompted | Answered | Said | Told | ToolStarted | ToolChanged


def _flushed(session: Session) -> tuple[Session, tuple[Update, ...]]:
    text = session.said.strip()
    quiet = Session(running=session.running, said="")
    return quiet, (AgentMessageChunk(text=text, recording=None, closing=False),) if text else ()


def _changed(event: ToolChanged) -> tuple[Update, ...]:
    if event.status in ENDED:
        return (ToolCallCompleted(tool_call_id=event.tool_call_id, content=event.content, agents=None),)
    if event.title is None:
        return ()
    return (ToolCallUpdate(tool_call_id=event.tool_call_id, title=event.title, at=event.at),)


def _said(session: Session, text: str) -> tuple[Session, tuple[Update, ...]]:
    gathered = Session(running=session.running, said=session.said + text)
    return (gathered, ()) if session.running else _flushed(gathered)


def _answered(session: Session) -> tuple[Session, tuple[Update, ...]]:
    flushed, updates = _flushed(Session(running=max(session.running - 1, 0), said=session.said))
    ended = () if flushed.running else (TurnEnded(working=False, agents=None),)
    return flushed, (*updates, *ended)


def step(session: Session, event: Heard) -> tuple[Session, tuple[Update, ...]]:
    match event:
        case Prompted():
            started = () if session.running else (TurnStarted(),)
            return Session(running=session.running + 1, said=session.said), started
        case Answered():
            return _answered(session)
        case Said(text=text):
            return _said(session, text)
        case Told(text=text):
            flushed, updates = _flushed(session)
            return flushed, (*updates, AgentMessageChunk(text=text, recording=None, closing=False))
        case ToolStarted(tool_call_id=tool_call_id, title=title):
            flushed, updates = _flushed(session)
            return flushed, (*updates, ToolCall(tool_call_id=tool_call_id, title=title))
        case ToolChanged():
            flushed, updates = _flushed(session)
            return flushed, (*updates, *_changed(event))
        case _:
            assert_never(event)


def prompt_meta(prompt: Prompt) -> dict[str, str]:
    interrupted = {"interrupted": "true"} if prompt.interrupted else {}
    failure = {} if prompt.failure is None else {"order_failed": prompt.failure}
    acknowledgement = {} if prompt.acknowledgement is None else {"acknowledgement": prompt.acknowledgement}
    return {**interrupted, **failure, **acknowledgement}
