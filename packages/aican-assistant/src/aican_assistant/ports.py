from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Coroutine, Mapping
    from datetime import datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class Prompt:
    text: str
    interrupted: bool
    failure: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Recording:
    name: str
    path: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentMessageChunk:
    text: str
    recording: Recording | None
    closing: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Task:
    id: str
    description: str
    kind: str


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnStarted:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnEnded:
    working: bool
    agents: tuple[Task, ...] | None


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
    agents: tuple[Task, ...] | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ClipStopRequested:
    pass


type Activity = TurnStarted | TurnEnded | ToolCall | ToolCallUpdate | ToolCallCompleted
type Update = AgentMessageChunk | ClipStopRequested | Activity


@dataclass(frozen=True, slots=True, kw_only=True)
class Words:
    instructions: str
    reply: str
    reply_text: str
    end_session: str
    end_session_text: str
    board: str
    play: str
    play_path: str
    play_label: str
    stop_clip: str
    refused_tool: str
    new_session: str
    unsaid: str
    foreground: str
    command_action: str
    search_action: str
    web_action: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolServer:
    name: str
    command: str
    args: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class AcceptedTools:
    servers: tuple[ToolServer, ...]
    commands: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Bridge:
    words: Words
    version: str
    heard: Callable[[Update], Awaitable[None]]
    board: Callable[[], str]
    voice_ready: Callable[[], Awaitable[bool]]
    until_voice_ready: Callable[[], Awaitable[None]]
    check_clip: Callable[[str], Awaitable[None]]
    accepted: AcceptedTools


class Assistant(Protocol):
    async def prompt(self, prompt: Prompt, /) -> None: ...
    async def tell(self, text: str, /) -> None: ...
    async def cancel(self) -> None: ...
    async def close(self) -> None: ...


class ToolRefusal(Protocol):
    def hoist(self) -> None: ...
    def lower(self) -> bool: ...


type Converse = Callable[[Assistant], Coroutine[object, object, None]]


@runtime_checkable
class AssistantPeer(Protocol):
    @property
    def unanswered_after(self) -> float: ...
    @property
    def attributes(self) -> Mapping[str, str]: ...
    @property
    def tool_refusal(self) -> ToolRefusal: ...
    async def serve(self, bridge: Bridge, converse: Converse, /) -> None: ...


@runtime_checkable
class AssistantAdapter(Adapter[AssistantPeer], Protocol):
    @property
    def reloadable(self) -> frozenset[str]: ...
