from dataclasses import dataclass
from typing import Protocol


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


@dataclass(frozen=True, slots=True, kw_only=True)
class Launch:
    agent: Agent
    saved: SessionStore
