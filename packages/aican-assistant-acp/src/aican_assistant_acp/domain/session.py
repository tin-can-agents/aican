from dataclasses import dataclass, replace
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

IDLE: Final = "idle"
UNTITLED: Final = "agent"


@dataclass(frozen=True, slots=True, kw_only=True)
class Child:
    session_id: str
    label: str
    running: bool
    message: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Session:
    running: int
    said: str
    children: tuple[Child, ...]


QUIET: Final = Session(running=0, said="", children=())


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
class Noticed:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Acted:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class ChildChanged:
    session_id: str
    label: str | None
    state: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ChildSaid:
    session_id: str
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ChildActed:
    session_id: str
    title: str
    at: datetime


type Heard = Prompted | Answered | Said | Told | Noticed | Acted | ChildChanged | ChildSaid | ChildActed


def _spoken(text: str) -> AgentMessageChunk:
    return AgentMessageChunk(text=text, recording=None, closing=False)


def _flushed(session: Session) -> tuple[Session, tuple[Update, ...]]:
    text = session.said.strip()
    return replace(session, said=""), (_spoken(text),) if text else ()


def _said(session: Session, text: str) -> tuple[Session, tuple[Update, ...]]:
    gathered = replace(session, said=session.said + text)
    return (gathered, ()) if session.running else _flushed(gathered)


def _answered(session: Session) -> tuple[Session, tuple[Update, ...]]:
    flushed, updates = _flushed(replace(session, running=max(session.running - 1, 0)))
    ended = () if flushed.running else (TurnEnded(working=False, agents=None),)
    return flushed, (*updates, *ended)


def _child(session: Session, session_id: str) -> Child | None:
    found = [child for child in session.children if child.session_id == session_id]
    return found[0] if found else None


def _kept(session: Session, child: Child) -> Session:
    others = tuple(each for each in session.children if each.session_id != child.session_id)
    return replace(session, children=(*others, child))


def _announced(session: Session, event: ChildChanged) -> tuple[Session, tuple[Update, ...]]:
    running = event.state != IDLE
    child = Child(session_id=event.session_id, label=event.label or UNTITLED, running=running, message="")
    started = (ToolCall(tool_call_id=child.session_id, title=child.label),) if running else ()
    return _kept(session, child), started


def _changed(session: Session, child: Child, event: ChildChanged) -> tuple[Session, tuple[Update, ...]]:
    labelled = replace(child, label=event.label or child.label)
    if event.state == IDLE and child.running:
        done = ToolCallCompleted(tool_call_id=child.session_id, content=child.message.strip(), agents=None)
        return _kept(session, replace(labelled, running=False, message="")), (done,)
    if event.state not in {None, IDLE} and not child.running:
        again = ToolCall(tool_call_id=child.session_id, title=labelled.label)
        return _kept(session, replace(labelled, running=True, message="")), (again,)
    return _kept(session, labelled), ()


def _child_changed(session: Session, event: ChildChanged) -> tuple[Session, tuple[Update, ...]]:
    child = _child(session, event.session_id)
    return _announced(session, event) if child is None else _changed(session, child, event)


def _child_said(session: Session, event: ChildSaid) -> tuple[Session, tuple[Update, ...]]:
    child = _child(session, event.session_id)
    if child is None:
        return session, ()
    return _kept(session, replace(child, message=child.message + event.text)), ()


def _child_acted(session: Session, event: ChildActed) -> tuple[Session, tuple[Update, ...]]:
    child = _child(session, event.session_id)
    if child is None or not child.running:
        return session, ()
    acted = ToolCallUpdate(tool_call_id=child.session_id, title=event.title, at=event.at)
    return _kept(session, replace(child, message="")), (acted,)


def _for_child(session: Session, event: ChildChanged | ChildSaid | ChildActed) -> tuple[Session, tuple[Update, ...]]:
    match event:
        case ChildChanged():
            return _child_changed(session, event)
        case ChildSaid():
            return _child_said(session, event)
        case ChildActed():
            return _child_acted(session, event)
        case _:
            assert_never(event)


def _for_root(session: Session, event: Said | Told | Noticed | Acted) -> tuple[Session, tuple[Update, ...]]:
    match event:
        case Said(text=text):
            return _said(session, text)
        case Told(text=text):
            flushed, updates = _flushed(session)
            return flushed, (*updates, _spoken(text))
        case Noticed(text=text):
            return session, (_spoken(text),)
        case Acted():
            return _flushed(session)
        case _:
            assert_never(event)


def step(session: Session, event: Heard) -> tuple[Session, tuple[Update, ...]]:
    match event:
        case Prompted():
            started = () if session.running else (TurnStarted(),)
            return replace(session, running=session.running + 1), started
        case Answered():
            return _answered(session)
        case ChildChanged() | ChildSaid() | ChildActed():
            return _for_child(session, event)
        case _:
            return _for_root(session, event)


def prompt_meta(prompt: Prompt) -> dict[str, str]:
    interrupted = {"interrupted": "true"} if prompt.interrupted else {}
    failure = {} if prompt.failure is None else {"order_failed": prompt.failure}
    acknowledgement = {} if prompt.acknowledgement is None else {"acknowledgement": prompt.acknowledgement}
    return {**interrupted, **failure, **acknowledgement}
