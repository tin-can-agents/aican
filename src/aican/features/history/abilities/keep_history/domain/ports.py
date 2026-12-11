from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from datetime import datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class Conversation:
    name: str
    directory: str | None
    updated_at: datetime


class Store(Protocol):
    async def keep(self, conversation: str, line: str, /) -> None: ...
    async def purge(self, before: datetime, /) -> None: ...
    async def conversations(self) -> tuple[Conversation, ...]: ...
    async def read(self, conversation: str, /) -> tuple[str, ...]: ...
