import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, assert_never

from aican.features.conversation.abilities.hold_conversation.domain.assistant import (
    Activity,
    ToolCall,
    ToolCallCompleted,
    ToolCallUpdate,
    TurnEnded,
    TurnStarted,
)
from aican.features.conversation.domain.board import (
    EMPTY_BOARD,
    Agent,
    Board,
    Finished,
    Task,
    act,
    finish,
    reconcile,
    start,
)
from aican.features.conversation.domain.turn_taking import AgentsChanged, AssistantBusy, AssistantIdle, Event, TurnOver

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime


def _time(moment: datetime | None) -> str | None:
    return None if moment is None else moment.isoformat(timespec="seconds")


def _agent(agent: Agent) -> dict[str, str | int | None]:
    return {
        "id": agent.id,
        "type": agent.kind,
        "description": agent.description,
        "since": _time(agent.since),
        "resumed": agent.resumed,
        "resumed_at": _time(agent.resumed_at),
        "last_action": agent.last_action,
        "last_action_at": _time(agent.last_action_at),
        "actions": agent.actions,
    }


def _finished(finished: Finished) -> dict[str, str | int | None]:
    return {
        **_agent(finished.agent),
        "ended": finished.ended.isoformat(timespec="seconds"),
        "last_message": finished.last_message,
    }


@dataclass(slots=True, kw_only=True)
class WorkBoard:
    clock: Callable[[], datetime]
    board: Board = field(default=EMPTY_BOARD)

    def _counted(self, board: Board, at: float) -> tuple[Event, ...]:
        before = len(self.board.at_work)
        self.board = board
        return () if len(board.at_work) == before else (AgentsChanged(at_work=len(board.at_work), at=at),)

    def _reconciled(self, agents: tuple[Task, ...] | None, leaving: str = "") -> Board:
        if agents is None:
            return self.board
        return reconcile(self.board, agents, at=self.clock(), leaving=leaving)[0]

    def events_of(self, activity: Activity, at: float) -> tuple[Event, ...]:
        match activity:
            case TurnStarted():
                return (AssistantBusy(at=at),)
            case TurnEnded(working=True, agents=agents):
                return (AssistantBusy(at=at), TurnOver(), *self._counted(self._reconciled(agents), at))
            case TurnEnded(agents=agents):
                return (AssistantIdle(), TurnOver(), *self._counted(self._reconciled(agents), at))
            case ToolCall(tool_call_id=agent_id, title=kind):
                return self._counted(start(self.board, agent_id=agent_id, kind=kind, at=self.clock())[0], at)
            case ToolCallCompleted(tool_call_id=agent_id, content=last_message, agents=agents):
                reconciled = self._reconciled(agents, leaving=agent_id)
                return self._counted(
                    finish(reconciled, agent_id=agent_id, last_message=last_message, at=self.clock())[0], at
                )
            case ToolCallUpdate(tool_call_id=agent_id, title=action, at=moment):
                self.board = act(self.board, agent_id=agent_id, action=action, at=moment)
                return ()
            case _:
                assert_never(activity)

    def report(self) -> str:
        return json.dumps(
            {
                "now": self.clock().isoformat(timespec="seconds"),
                "at_work": [_agent(agent) for agent in self.board.at_work],
                "finished": [_finished(finished) for finished in self.board.finished],
            },
            ensure_ascii=False,
        )
