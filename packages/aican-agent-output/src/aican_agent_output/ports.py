from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from contextlib import AbstractAsyncContextManager
    from datetime import datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class Conversation:
    name: str
    directory: str | None
    updated_at: datetime


class Feed(Protocol):
    def live(self) -> AbstractAsyncContextManager[AsyncIterator[str]]: ...
    def current(self) -> AbstractAsyncContextManager[AsyncIterator[str]]: ...
    async def earlier(self, conversation: str, /) -> tuple[str, ...]: ...
    async def conversations(self) -> tuple[Conversation, ...]: ...


@runtime_checkable
class AgentOutput(Protocol):
    async def follow(self, feed: Feed, /) -> None: ...


@runtime_checkable
class AgentOutputAdapter(Adapter[AgentOutput], Protocol): ...
