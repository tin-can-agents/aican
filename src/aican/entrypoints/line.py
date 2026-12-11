import logging
from typing import TYPE_CHECKING

import anyio

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aican_assistant import ports

    from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
    from aican.features.conversation.abilities.hold_conversation.domain.ports import Assistant

logger = logging.getLogger(__name__)


class Line:
    def __init__(self) -> None:
        self.hung_up: bool = False
        self._assistant: Assistant | None = None
        self._refusal: ports.ToolRefusal | None = None
        self._called: anyio.Event = anyio.Event()

    def take(self, assistant: Assistant, refusal: ports.ToolRefusal) -> None:
        self._assistant, self._refusal = assistant, refusal

    def free(self) -> None:
        self._assistant, self._refusal = None, None

    def call(self) -> None:
        self._called.set()

    async def prompt(self, prompt: Prompt) -> None:
        if self._assistant is None:
            logger.info("no agent to hear %r", prompt.text)
            return
        await self._assistant.prompt(prompt)

    async def tell(self, text: str) -> None:
        if self._assistant is not None:
            await self._assistant.tell(text)

    async def cancel(self) -> None:
        if self._assistant is not None:
            await self._assistant.cancel()

    async def close(self) -> None:
        assistant = self._assistant
        self.hung_up, self._called = True, anyio.Event()
        self.free()
        if assistant is not None:
            await assistant.close()

    def hoist(self) -> None:
        if self._refusal is not None:
            self._refusal.hoist()

    def lower(self) -> bool:
        return self._refusal is not None and self._refusal.lower()

    async def held(self, conversation: Callable[[], Awaitable[None]]) -> None:
        while await self._hung_up_after(conversation):
            logger.info("the agent is gone, the bridge waits for a new call")
            await self._called.wait()
            logger.info("a new call: the bridge launches a new agent")

    async def _hung_up_after(self, conversation: Callable[[], Awaitable[None]]) -> bool:
        self.hung_up = False
        await conversation()
        return self.hung_up
