import logging
import math
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final

import anyio
from aican_agent_output.discovery import agent_output_adapter
from aican_agent_output.ports import Conversation

from aican.entrypoints.adapters import adapter_named, context_of, table_of
from aican.entrypoints.lifecycle import published
from aican.features.history.abilities.keep_history.domain.message import Message
from aican.features.history.abilities.keep_history.implementation.history_files import HistoryFiles, HistoryOff
from aican.features.history.abilities.keep_history.implementation.keep_history import History

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterator, Callable
    from contextlib import AbstractAsyncContextManager
    from datetime import datetime
    from pathlib import Path

    from aican_assistant import ports
    from aican_kernel.adapter import Publish

    from aican.configuration.settings import AgentOutputSettings

AGENT_OUTPUT: Final = "agent_output"
PURGED_EVERY: Final = 3600.0

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Fed:
    history: History

    def live(self) -> AbstractAsyncContextManager[AsyncIterator[str]]:
        return self.history.live()

    def current(self) -> AbstractAsyncContextManager[AsyncIterator[str]]:
        return self.history.current()

    async def earlier(self, conversation: str, /) -> tuple[str, ...]:
        return await self.history.earlier(conversation)

    async def conversations(self) -> tuple[Conversation, ...]:
        kept = await self.history.conversations()
        return tuple(
            Conversation(name=each.name, directory=each.directory, updated_at=each.updated_at) for each in kept
        )


async def _sent(name: str, settings: AgentOutputSettings, feed: Fed, publish: Publish) -> None:
    try:
        adapter = adapter_named(agent_output_adapter, name, "agent output")
        opening = adapter.opened(
            table_of(settings, name), context_of(AGENT_OUTPUT, publish, partial(table_of, settings, name))
        )
        async with published(AGENT_OUTPUT, opening, publish) as output:
            await output.follow(feed)
    except* (LookupError, OSError, RuntimeError, ValueError) as errors:
        logger.warning("the output %s of the agent stopped: %s", name, "; ".join(map(str, errors.exceptions)))


@asynccontextmanager
async def opened_agent_output(
    settings: AgentOutputSettings, directory: Path, now: Callable[[], datetime], publish: Publish
) -> AsyncGenerator[Callable[[ports.AgentOutput], None]]:
    told, heard = anyio.create_memory_object_stream[Message](math.inf)
    files = HistoryFiles(directory)
    history = History(store=files if settings.history else HistoryOff(files), now=now, days=settings.retention)

    def tell(output: ports.AgentOutput) -> None:
        told.send_nowait(
            Message(conversation=output.conversation, directory=output.directory, at=now(), params=output.params)
        )

    async with told, heard, anyio.create_task_group() as outputs:
        _ = outputs.start_soon(history.purge_every, PURGED_EVERY)
        for name in settings.adapters:
            _ = outputs.start_soon(_sent, name, settings, Fed(history=history), publish)
        async with anyio.create_task_group() as keeping:
            _ = keeping.start_soon(history.keep, heard)
            try:
                yield tell
            finally:
                told.close()
        outputs.cancel_scope.cancel()
