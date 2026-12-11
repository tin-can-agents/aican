from dataclasses import dataclass
from typing import TYPE_CHECKING

import anyio

from aican.features.conversation.abilities.hold_conversation.domain.assistant import (
    AgentMessageChunk,
    ClipStopRequested,
)
from aican.features.conversation.domain.turn_taking import Asked, ClipStopAsked, Event
from aican.features.speaking.domain.text import sentences_of

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from anyio.abc import ObjectReceiveStream, ObjectSendStream

    from aican.features.conversation.abilities.hold_conversation.domain.assistant import SessionUpdate
    from aican.features.conversation.abilities.hold_conversation.domain.ports import Assistant
    from aican.features.conversation.abilities.hold_conversation.implementation.work_board import WorkBoard
    from aican.features.understanding.abilities.understand.domain.ports import Flag


@dataclass(frozen=True, slots=True, kw_only=True)
class AssistantSide:
    assistant: Assistant
    updates: ObjectReceiveStream[SessionUpdate]
    board: WorkBoard
    tool_refusal: Flag
    unanswered_after: float
    attributes: Mapping[str, str]
    worked: Callable[[Event], None]


async def relay_updates(side: AssistantSide, events: ObjectSendStream[Event]) -> None:
    async for update in side.updates:
        match update:
            case AgentMessageChunk(text=text, recording=recording, closing=closing):
                recordings = () if recording is None else (recording,)
                await events.send(Asked(sentences=(*sentences_of(text), *recordings), ending=closing))
            case ClipStopRequested():
                await events.send(ClipStopAsked(at=anyio.current_time()))
            case _:
                for event in side.board.events_of(update, anyio.current_time()):
                    side.worked(event)
                    await events.send(event)
