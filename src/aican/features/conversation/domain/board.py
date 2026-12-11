from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from datetime import datetime

KEPT_FINISHED: Final = 20


@dataclass(frozen=True, slots=True, kw_only=True)
class Agent:
    id: str
    kind: str
    since: datetime
    description: str
    background: bool
    resumed: int
    resumed_at: datetime | None
    last_action: str
    last_action_at: datetime | None
    actions: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Finished:
    agent: Agent
    ended: datetime
    last_message: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Board:
    at_work: tuple[Agent, ...]
    finished: tuple[Finished, ...]


EMPTY_BOARD: Final = Board(at_work=(), finished=())

type Changed = tuple[Board, int | None]


def _starting(*, agent_id: str, kind: str, at: datetime, description: str, background: bool) -> Agent:
    return Agent(
        id=agent_id,
        kind=kind,
        since=at,
        description=description,
        background=background,
        resumed=0,
        resumed_at=None,
        last_action="",
        last_action_at=None,
        actions=0,
    )


def _resumed(paused: Finished, at: datetime) -> Agent:
    return replace(paused.agent, resumed=paused.agent.resumed + 1, resumed_at=at)


def start(board: Board, *, agent_id: str, kind: str, at: datetime) -> Changed:
    if not kind or any(agent.id == agent_id for agent in board.at_work):
        return board, None
    paused = tuple(finished for finished in board.finished if finished.agent.id == agent_id)
    agent = (
        _resumed(paused[0], at)
        if paused
        else _starting(agent_id=agent_id, kind=kind, at=at, description="", background=False)
    )
    started = replace(
        board,
        at_work=(*board.at_work, agent),
        finished=tuple(finished for finished in board.finished if finished.agent.id != agent_id),
    )
    return started, len(started.at_work)


def finish(board: Board, *, agent_id: str, last_message: str, at: datetime) -> Changed:
    done = tuple(agent for agent in board.at_work if agent.id == agent_id)
    if not done:
        return board, None
    left = tuple(agent for agent in board.at_work if agent.id != agent_id)
    finished = (*board.finished, Finished(agent=done[0], ended=at, last_message=last_message))
    return replace(board, at_work=left, finished=finished[-KEPT_FINISHED:]), len(left)


def _acted(agent: Agent, action: str, at: datetime) -> Agent:
    counted = replace(agent, actions=agent.actions + 1)
    if agent.last_action_at is not None and at < agent.last_action_at:
        return counted
    return replace(counted, last_action=action, last_action_at=at)


def act(board: Board, *, agent_id: str, action: str, at: datetime) -> Board:
    return replace(
        board,
        at_work=tuple(_acted(agent, action, at) if agent.id == agent_id else agent for agent in board.at_work),
    )
