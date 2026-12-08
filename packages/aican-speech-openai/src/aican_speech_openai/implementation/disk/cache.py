import hashlib
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import anyio

from aican_speech_openai.domain.clips import clip_name, keyed, stale

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class CachedVoice:
    voice: Callable[[str], Awaitable[bytes | None]]
    directory: Path
    key: str
    asked: set[str] = field(default_factory=set)

    def _path(self, sentence: str) -> anyio.Path:
        digest = hashlib.sha256(keyed(self.key, sentence).encode()).hexdigest()
        return anyio.Path(self.directory) / clip_name(digest)

    async def __call__(self, sentence: str, /) -> bytes | None:
        path = self._path(sentence)
        self.asked.add(path.name)
        if await path.exists():
            return await path.read_bytes()
        pcm = await self.voice(sentence)
        if pcm is not None:
            await path.parent.mkdir(parents=True, exist_ok=True)
            _ = await path.write_bytes(pcm)
        return pcm

    async def stored(self, sentence: str, /) -> bytes | None:
        path = self._path(sentence)
        return await path.read_bytes() if await path.exists() else None

    async def prune(self) -> None:
        folder = anyio.Path(self.directory)
        names = stale([path.name async for path in folder.glob("*")], frozenset(self.asked))
        for name in names:
            await (folder / name).unlink(missing_ok=True)
        if names:
            logger.info("%d stale clips removed from %s", len(names), self.directory)


@dataclass(frozen=True, slots=True, kw_only=True)
class Clips:
    directory: Path

    def __call__(self, voice: Callable[[str], Awaitable[bytes | None]], name: str, key: str, /) -> CachedVoice:
        return CachedVoice(voice=voice, directory=self.directory / name, key=key)
