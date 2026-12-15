from dataclasses import dataclass, replace
from enum import Enum
from typing import assert_never


@dataclass(frozen=True, slots=True, kw_only=True)
class Arrived:
    speaker: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Departed:
    speaker: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionStarted:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionStopped:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Spoke:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnRuns:
    running: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentsAtWork:
    count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class HungUp:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentQuit:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class EndConfirmed:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class GraceLasted:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class TransportChanged:
    tells_presence: bool


type Event = (
    Arrived
    | Departed
    | SessionStarted
    | SessionStopped
    | Spoke
    | TurnRuns
    | AgentsAtWork
    | HungUp
    | AgentQuit
    | EndConfirmed
    | GraceLasted
    | TransportChanged
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Wake:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Call:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Leave:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitGrace:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Sleep:
    pass


type Command = Wake | Call | Leave | AwaitGrace | Sleep


class Phase(Enum):
    ASLEEP = "asleep"
    IN_CONVERSATION = "in conversation"
    HUNG_UP = "hung up"


@dataclass(frozen=True, slots=True, kw_only=True)
class Standby:
    tells_presence: bool
    phase: Phase
    there: frozenset[str]
    in_a_turn: bool
    agents: int
    grace: int | None
    next_ticket: int


type Step = tuple[Standby, tuple[Command, ...]]


def asleep(*, tells_presence: bool, there: frozenset[str]) -> Standby:
    return Standby(
        tells_presence=tells_presence,
        phase=Phase.ASLEEP,
        there=there,
        in_a_turn=False,
        agents=0,
        grace=None,
        next_ticket=0,
    )


def _needed(state: Standby) -> bool:
    return bool(state.there) or state.in_a_turn or state.agents > 0


def _rest(state: Standby, commands: tuple[Command, ...]) -> Step:
    if _needed(state):
        return replace(state, grace=None), commands
    if state.phase is Phase.ASLEEP or state.grace is not None:
        return state, commands
    ticket = state.next_ticket
    return replace(state, grace=ticket, next_ticket=ticket + 1), (*commands, AwaitGrace(ticket=ticket))


def _called(state: Standby) -> Step:
    called = replace(state, phase=Phase.IN_CONVERSATION)
    match state.phase:
        case Phase.ASLEEP:
            return _rest(called, (Wake(),))
        case Phase.HUNG_UP:
            return _rest(called, (Call(),))
        case Phase.IN_CONVERSATION:
            return _rest(called, ())
        case _:
            assert_never(state.phase)


def _slept(state: Standby) -> Step:
    return replace(state, phase=Phase.ASLEEP, grace=None), (Sleep(),)


def _on_presence(state: Standby, event: Arrived | Departed) -> Step:
    match event:
        case Arrived(speaker=speaker) if speaker in state.there:
            return state, ()
        case Arrived(speaker=speaker):
            return _called(replace(state, there=state.there | {speaker}))
        case Departed(speaker=speaker):
            return _rest(replace(state, there=state.there - {speaker}), ())
        case _:
            assert_never(event)


def _on_session(state: Standby, event: SessionStarted | SessionStopped) -> Step:
    match event:
        case SessionStarted():
            return _called(state)
        case SessionStopped():
            return state, (Leave(),) if state.phase is Phase.IN_CONVERSATION else ()
        case _:
            assert_never(event)


def _on_work(state: Standby, event: Spoke | TurnRuns | AgentsAtWork) -> Step:
    match event:
        case Spoke():
            return _rest(replace(state, grace=None), ())
        case TurnRuns(running=running):
            return _rest(replace(state, in_a_turn=running), ())
        case AgentsAtWork(count=count):
            return _rest(replace(state, agents=count), ())
        case _:
            assert_never(event)


def _on_end(state: Standby, event: HungUp | AgentQuit | EndConfirmed | GraceLasted) -> Step:
    match event:
        case HungUp():
            return replace(state, phase=Phase.HUNG_UP, in_a_turn=False, agents=0), ()
        case AgentQuit() if state.phase is Phase.HUNG_UP and not state.tells_presence:
            return _slept(state)
        case AgentQuit():
            return _rest(state, ())
        case EndConfirmed():
            return (state, ()) if state.phase is Phase.ASLEEP else _slept(state)
        case GraceLasted(ticket=ticket):
            return _slept(state) if ticket == state.grace else (state, ())
        case _:
            assert_never(event)


def step(state: Standby, event: Event) -> Step:
    match event:
        case Arrived() | Departed():
            return _on_presence(state, event)
        case SessionStarted() | SessionStopped():
            return _on_session(state, event)
        case Spoke() | TurnRuns() | AgentsAtWork():
            return _on_work(state, event)
        case HungUp() | AgentQuit() | EndConfirmed() | GraceLasted():
            return _on_end(state, event)
        case TransportChanged(tells_presence=tells_presence):
            return _rest(replace(state, tells_presence=tells_presence, there=frozenset()), ())
        case _:
            assert_never(event)
