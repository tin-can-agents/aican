from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING, Final

from aican_assistant.ports import (
    AgentMessageChunk,
    ToolCall,
    ToolCallCompleted,
    ToolCallUpdate,
    TurnEnded,
    TurnStarted,
    Unsaid,
)

if TYPE_CHECKING:
    from datetime import datetime

    from aican_assistant.ports import Update

IDLE: Final = "idle"
UNTITLED: Final = "agent"
UNTITLED_COMMAND: Final = "command"
COMMAND_TOOLS: Final = frozenset({"Bash", "PowerShell"})
COMPLETED: Final = "completed"
ENDED_CALLS: Final = frozenset({COMPLETED, "failed"})


@dataclass(frozen=True, slots=True, kw_only=True)
class Child:
    session_id: str
    label: str
    running: bool
    message: str


class Phase(Enum):
    CALLED = "called"
    RUNNING = "running"
    EXITED = "exited"


@dataclass(frozen=True, slots=True, kw_only=True)
class Call:
    tool_call_id: str
    title: str
    tool: str | None
    background: bool
    phase: Phase


@dataclass(frozen=True, slots=True, kw_only=True)
class Session:
    running: int
    written: int
    writing: str
    said: int
    reminding: bool
    aloud: bool
    unreported: bool
    delegated: bool
    unannounced: bool
    words: tuple[str, ...]
    refused: bool
    cancelling: bool
    children: tuple[Child, ...]
    calls: tuple[Call, ...]
    compacting: bool
    held: tuple[str, ...]


QUIET: Final = Session(
    running=0,
    written=0,
    writing="",
    said=0,
    reminding=False,
    aloud=False,
    unreported=False,
    delegated=False,
    unannounced=False,
    words=(),
    refused=False,
    cancelling=False,
    children=(),
    calls=(),
    compacting=False,
    held=(),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Prompted:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Asked:
    words: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class UsedTool:
    speaking: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class UnsaidLimit:
    ratio: int
    floor: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Answered:
    stopped: bool
    limit: UnsaidLimit


@dataclass(frozen=True, slots=True, kw_only=True)
class Rejected:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Said:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Spoke:
    chunk: AgentMessageChunk


@dataclass(frozen=True, slots=True, kw_only=True)
class Told:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Noticed:
    text: str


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


@dataclass(frozen=True, slots=True, kw_only=True)
class Called:
    tool_call_id: str
    title: str | None
    tool: str | None
    background: bool
    status: str | None
    exited: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Billed:
    reports: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Closed:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Blocked:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Compacting:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Compacted:
    text: str
    stopped: bool


class Unheard(Enum):
    TEXT = "text"
    RESULT = "result"


@dataclass(frozen=True, slots=True, kw_only=True)
class Remind:
    unheard: Unheard


@dataclass(frozen=True, slots=True, kw_only=True)
class Delegate:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Refuse:
    words: tuple[str, ...]
    told: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Hold:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Deliver:
    words: tuple[str, ...]


type Heard = (
    Prompted
    | Asked
    | UsedTool
    | Answered
    | Rejected
    | Said
    | Spoke
    | Told
    | Noticed
    | Blocked
    | Compacting
    | Compacted
    | ChildChanged
    | ChildSaid
    | ChildActed
    | Called
    | Billed
    | Closed
)
type Outcome = Update | Remind | Delegate | Refuse | Hold | Deliver


def _spoken(text: str) -> AgentMessageChunk:
    return AgentMessageChunk(text=text, recording=None, closing=False)


def _unsaid(session: Session, limit: UnsaidLimit) -> bool:
    beyond = session.written > limit.ratio * session.said
    return beyond and (not session.said or session.written > limit.floor)


def _unheard(session: Session, event: Answered) -> Unheard | None:
    if session.reminding or event.stopped:
        return None
    if session.unreported:
        return Unheard.RESULT
    return Unheard.TEXT if _unsaid(session, event.limit) else None


def _reminded(session: Session, unheard: Unheard) -> tuple[Session, Remind]:
    return replace(session, running=1, reminding=True), Remind(unheard=unheard)


def _unsaid_told(session: Session, unheard: Unheard, limit: UnsaidLimit) -> tuple[Update, ...]:
    if unheard is Unheard.RESULT:
        return ()
    unsaid = Unsaid(
        said=session.said,
        written=session.written,
        ratio=limit.ratio,
        floor=limit.floor,
        text=session.writing,
    )
    return (unsaid,)


def _answered(session: Session, event: Answered) -> tuple[Session, tuple[Outcome, ...]]:
    running = max(session.running - 1, 0)
    if running or session.compacting:
        return replace(session, running=running, cancelling=False), ()
    unheard = _unheard(session, event)
    if unheard is not None:
        reminded, remind = _reminded(replace(session, cancelling=False), unheard)
        return reminded, (*_unsaid_told(session, unheard, event.limit), remind)
    return _ended(session)


def _ended(session: Session) -> tuple[Session, tuple[Outcome, ...]]:
    ended = replace(
        session,
        running=0,
        written=0,
        writing="",
        said=0,
        reminding=False,
        aloud=False,
        unreported=False,
        unannounced=False,
        words=(),
        refused=False,
        cancelling=False,
    )
    return ended, (TurnEnded(working=False),)


def _rejected(session: Session, event: Rejected) -> tuple[Session, tuple[Outcome, ...]]:
    running = max(session.running - 1, 0)
    if running or session.compacting:
        return replace(session, running=running, cancelling=False), (_spoken(event.text),)
    ended, outcomes = _ended(session)
    return ended, (_spoken(event.text), *outcomes)


def _for_answer(session: Session, event: Answered | Rejected) -> tuple[Session, tuple[Outcome, ...]]:
    match event:
        case Answered():
            return _answered(session, event)
        case _:
            return _rejected(session, event)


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
        done = ToolCallCompleted(tool_call_id=child.session_id, content=child.message.strip())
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
        case _:
            return _child_acted(session, event)


def _call(session: Session, tool_call_id: str) -> Call:
    found = [call for call in session.calls if call.tool_call_id == tool_call_id]
    unknown = Call(
        tool_call_id=tool_call_id,
        title=UNTITLED_COMMAND,
        tool=None,
        background=False,
        phase=Phase.CALLED,
    )
    return found[0] if found else unknown


def _merged(call: Call, event: Called) -> Call:
    return replace(
        call,
        title=event.title or call.title,
        tool=event.tool or call.tool,
        background=event.background or call.background,
    )


def _others(session: Session, call: Call) -> tuple[Call, ...]:
    return tuple(each for each in session.calls if each.tool_call_id != call.tool_call_id)


def _kept_call(session: Session, call: Call) -> Session:
    return replace(session, calls=(*_others(session, call), call))


def _launched(call: Call, event: Called) -> bool:
    return event.status == COMPLETED and not event.exited and call.background and call.tool in COMMAND_TOOLS


def _called(session: Session, event: Called) -> tuple[Session, tuple[Update, ...]]:
    call = _merged(_call(session, event.tool_call_id), event)
    if call.phase is not Phase.CALLED:
        return _kept_call(session, replace(call, phase=Phase.EXITED) if event.exited else call), ()
    if _launched(call, event):
        started = ToolCall(tool_call_id=call.tool_call_id, title=call.title)
        return _kept_call(session, replace(call, phase=Phase.RUNNING)), (started,)
    if event.status in ENDED_CALLS:
        return replace(session, calls=_others(session, call)), ()
    return _kept_call(session, call), ()


def _finished(calls: tuple[Call, ...]) -> tuple[Update, ...]:
    return tuple(ToolCallCompleted(tool_call_id=call.tool_call_id, content="") for call in calls)


def _reported(session: Session, *, unreported: bool) -> tuple[Session, tuple[Outcome, ...]]:
    if not unreported:
        return session, ()
    if session.running:
        return replace(session, unreported=True), ()
    reminded, remind = _reminded(session, Unheard.RESULT)
    return reminded, (TurnStarted(), remind)


def _billed(session: Session, event: Billed) -> tuple[Session, tuple[Outcome, ...]]:
    running = tuple(call for call in session.calls if call.phase is Phase.RUNNING)
    exited = tuple(call for call in session.calls if call.phase is Phase.EXITED)
    unreported = event.reports and not session.aloud and not session.reminding
    reported, outcomes = _reported(replace(session, calls=running, aloud=False), unreported=unreported)
    return reported, (*_finished(exited), *outcomes)


def _closed(session: Session) -> tuple[Session, tuple[Update, ...]]:
    counted = tuple(call for call in session.calls if call.phase is not Phase.CALLED)
    return replace(session, calls=()), _finished(counted)


def _for_calls(session: Session, event: Called | Billed | Closed) -> tuple[Session, tuple[Outcome, ...]]:
    match event:
        case Called():
            return _called(session, event)
        case Billed():
            return _billed(session, event)
        case _:
            return _closed(session)


def _for_root(session: Session, event: Said | Spoke | Told | Noticed) -> tuple[Session, tuple[Outcome, ...]]:
    match event:
        case Said(text=text):
            if not session.running:
                return session, ()
            return replace(session, written=session.written + len(text.strip()), writing=session.writing + text), ()
        case Spoke(chunk=chunk):
            said = session.said + len(chunk.text.strip())
            return replace(session, said=said, aloud=True, unannounced=False), (chunk,)
        case _:
            return session, (_spoken(event.text),)


def _prompted(session: Session) -> tuple[Session, tuple[Outcome, ...]]:
    if session.running:
        return replace(session, running=session.running + 1), ()
    return replace(session, running=1, said=0, delegated=False), (TurnStarted(),)


def _asked(session: Session, event: Asked) -> tuple[Session, tuple[Outcome, ...]]:
    if session.compacting:
        return replace(session, held=(*session.held, *event.words)), (Hold(),)
    if not session.running:
        started, outcomes = _prompted(session)
        return replace(started, unannounced=True, words=event.words), outcomes
    words = (*session.words, *event.words) if session.unannounced else session.words
    return replace(session, running=session.running + 1, words=words), ()


def _used(session: Session, event: UsedTool) -> tuple[Session, tuple[Outcome, ...]]:
    if event.speaking:
        return replace(session, unannounced=False), ()
    if not session.unannounced or session.cancelling:
        return session, ()
    told = not session.refused
    refused = replace(session, refused=True, cancelling=True, running=session.running + told)
    return refused, (Refuse(words=session.words if told else (), told=told),)


def _blocked(session: Session) -> tuple[Session, tuple[Outcome, ...]]:
    if session.delegated:
        return session, ()
    return replace(session, delegated=True), (Delegate(),)


def _compacting(session: Session, event: Compacting) -> tuple[Session, tuple[Outcome, ...]]:
    if session.compacting:
        return session, ()
    started = () if session.running else (TurnStarted(),)
    return replace(session, compacting=True), (*started, _spoken(event.text))


def _compacted(session: Session, event: Compacted) -> tuple[Session, tuple[Outcome, ...]]:
    if not session.compacting:
        return session, ()
    over = replace(session, compacting=False, held=())
    said = () if event.stopped else (_spoken(event.text),)
    if session.held and not event.stopped:
        delivered, _ = _asked(over, Asked(words=session.held))
        return delivered, (*said, Deliver(words=session.held))
    ended, outcomes = (over, ()) if session.running else _ended(over)
    return ended, (*said, *outcomes)


def _for_agent(session: Session, event: Blocked | Compacting | Compacted) -> tuple[Session, tuple[Outcome, ...]]:
    match event:
        case Blocked():
            return _blocked(session)
        case Compacting():
            return _compacting(session, event)
        case _:
            return _compacted(session, event)


def _for_turn(session: Session, event: Prompted | Asked | UsedTool) -> tuple[Session, tuple[Outcome, ...]]:
    match event:
        case Prompted():
            return _prompted(session)
        case Asked():
            return _asked(session, event)
        case _:
            return _used(session, event)


def step(session: Session, event: Heard) -> tuple[Session, tuple[Outcome, ...]]:
    match event:
        case Prompted() | Asked() | UsedTool():
            return _for_turn(session, event)
        case Answered() | Rejected():
            return _for_answer(session, event)
        case Blocked() | Compacting() | Compacted():
            return _for_agent(session, event)
        case ChildChanged() | ChildSaid() | ChildActed():
            return _for_child(session, event)
        case Called() | Billed() | Closed():
            return _for_calls(session, event)
        case _:
            return _for_root(session, event)
