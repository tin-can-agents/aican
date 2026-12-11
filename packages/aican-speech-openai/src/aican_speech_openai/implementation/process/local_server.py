import logging
from contextlib import asynccontextmanager
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING, Final

import anyio

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

logger = logging.getLogger(__name__)

SCRIPT: Final = Path(str(files("aican_speech_openai").joinpath("resources", "voxtral.sh")))


class LocalServer:
    def __init__(self, script: Path) -> None:
        self._script: Path = script
        self._holders: int = 0
        self._launched: bool = False
        self._turn: anyio.Lock = anyio.Lock()

    @asynccontextmanager
    async def held(self, *, launch: bool) -> AsyncGenerator[None]:
        self._holders += 1
        self._launched = self._launched or launch
        try:
            yield
        finally:
            self._holders -= 1
            with anyio.CancelScope(shield=True):
                await self._released()

    async def start(self) -> str | None:
        async with self._turn:
            with anyio.CancelScope(shield=True):
                return await self._run("start", "--no-block", "--owned")

    async def up(self) -> str | None:
        return await self._run("wait")

    async def _released(self) -> None:
        async with self._turn:
            if self._holders or not self._launched:
                return
            self._launched = False
            reason = await self._run("release")
        if reason is not None:
            logger.warning("the local speech server could not be released: %s", reason)

    async def _run(self, *arguments: str) -> str | None:
        try:
            done = await anyio.run_process([self._script, *arguments], check=False, start_new_session=True)
        except OSError as error:
            return str(error)
        return None if done.returncode == 0 else done.stderr.decode(errors="replace").strip()


LOCAL: Final = LocalServer(SCRIPT)
