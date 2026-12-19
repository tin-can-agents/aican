from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime

    from aican.features.conversation.domain.turn_taking import Recording


@dataclass(frozen=True, slots=True, kw_only=True)
class Prompt:
    text: str
    interrupted: bool
    notes: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentMessageChunk:
    text: str
    recording: Recording | None
    closing: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnStarted:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnEnded:
    working: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCall:
    tool_call_id: str
    title: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCallUpdate:
    tool_call_id: str
    title: str
    at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCallCompleted:
    tool_call_id: str
    content: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ClipStopRequested:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Unsaid:
    said: int
    written: int
    ratio: int
    floor: int
    text: str


type Activity = TurnStarted | TurnEnded | ToolCall | ToolCallUpdate | ToolCallCompleted
type SessionUpdate = AgentMessageChunk | ClipStopRequested | Unsaid | Activity
