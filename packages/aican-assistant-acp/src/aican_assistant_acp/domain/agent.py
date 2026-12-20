from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from aican_assistant_acp.domain.session import UnsaidLimit


@dataclass(frozen=True, slots=True, kw_only=True)
class Agent:
    command: str
    args: tuple[str, ...]
    environment: dict[str, str]
    inherited: tuple[str, ...]
    directory: str
    tool_title: str
    tool_meta: dict[str, object]
    foreground_limit: float
    session_meta: dict[str, object]
    relaunches: int
    relaunch_after: float


class SessionStore(Protocol):
    def read(self) -> str | None: ...

    def write(self, session_id: str) -> None: ...

    def forget(self) -> None: ...


class UnsaidLimits(Protocol):
    def current(self) -> UnsaidLimit: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Launch:
    agent: Agent
    saved: SessionStore
    unsaid: UnsaidLimits
