from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import anyio

from aican.entrypoints.speech import voice_of

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_acknowledgement.ports import Prepare
    from aican_speech.ports import Synthesis


class Voices:
    def __init__(self, engine: Synthesis) -> None:
        self.engine: Synthesis = engine
        self.target: Synthesis = engine
        self.ready: bool = False
        self._followers: list[Prepare] = []
        self._lock: anyio.Lock = anyio.Lock()

    async def whole(self, sentence: str, /) -> bytes | None:
        return await voice_of(self.engine, sentence)

    async def _told(self, prepare: Prepare, voice: Synthesis) -> None:
        await prepare(voice, live=self.engine.fingerprint)

    async def prepare(self, voice: Synthesis, /) -> None:
        async with self._lock:
            for follower in tuple(self._followers):
                await self._told(follower, voice)

    async def refresh(self) -> None:
        if self.ready:
            await self.prepare(self.target)

    async def _caught_up(self, prepare: Prepare) -> None:
        async with self._lock:
            await self._told(prepare, self.engine)
            if self.target is not self.engine:
                await self._told(prepare, self.target)

    @asynccontextmanager
    async def following(self, prepare: Prepare, /) -> AsyncGenerator[None]:
        self._followers.append(prepare)
        try:
            if self.ready:
                await self._caught_up(prepare)
            yield
        finally:
            self._followers.remove(prepare)
