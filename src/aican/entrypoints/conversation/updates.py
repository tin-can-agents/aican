import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

import anyio

from aican.features.conversation.abilities.hold_conversation.domain.assistant import (
    AgentMessageChunk,
    ClipStopRequested,
    Unsaid,
)
from aican.features.conversation.domain.turn_taking import Asked, ClipStopAsked, Event
from aican.features.conversation.domain.turn_trace import Unsaid as UnsaidReport
from aican.features.speaking.domain.text import for_the_ear, split_sentences
from aican.features.speaking.domain.text_stages import through

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from anyio.abc import ObjectReceiveStream, ObjectSendStream

    from aican.features.conversation.abilities.hold_conversation.domain.assistant import SessionUpdate
    from aican.features.conversation.abilities.hold_conversation.domain.ports import Assistant, Telemetry
    from aican.features.conversation.abilities.hold_conversation.implementation.work_board import WorkBoard
    from aican.features.speaking.domain.text_stages import TextStage
    from aican.features.understanding.abilities.understand.domain.ports import Flag

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class AssistantSide:
    assistant: Assistant
    updates: ObjectReceiveStream[SessionUpdate]
    board: WorkBoard
    tool_refusal: Flag
    unanswered_after: float
    attributes: Mapping[str, str]
    worked: Callable[[Event], None]


def _sentences(stages: Sequence[TextStage], text: str) -> tuple[str, ...]:
    passed = through(stages, for_the_ear(text))
    for trim in passed.trims:
        logger.info("%s removed from the agent's reply: %r", trim.reason, trim.removed)
    return split_sentences(passed.text)


def _reported(unsaid: Unsaid) -> UnsaidReport:
    return UnsaidReport(
        said=unsaid.said,
        written=unsaid.written,
        ratio=unsaid.ratio,
        floor=unsaid.floor,
        text=unsaid.text,
        at=anyio.current_time(),
    )


async def relay_updates(
    side: AssistantSide, stages: Sequence[TextStage], events: ObjectSendStream[Event], telemetry: Telemetry
) -> None:
    async for update in side.updates:
        match update:
            case AgentMessageChunk(text=text, recording=recording, closing=closing):
                recordings = () if recording is None else (recording,)
                await events.send(Asked(sentences=(*_sentences(stages, text), *recordings), ending=closing))
            case ClipStopRequested():
                await events.send(ClipStopAsked(at=anyio.current_time()))
            case Unsaid():
                telemetry(_reported(update))
            case _:
                for event in side.board.events_of(update, anyio.current_time()):
                    side.worked(event)
                    await events.send(event)
