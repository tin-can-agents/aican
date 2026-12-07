import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Final
from urllib.parse import urlsplit

import anyio

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

logger = logging.getLogger(__name__)

HOSTS: Final = frozenset({"127.0.0.1", "localhost", "::1"})
PORT: Final = 8123
SCRIPT: Final = Path(__file__).parents[2] / "server" / "voxtral.sh"


def served_here(url: str) -> bool:
    address = urlsplit(url)
    return address.hostname in HOSTS and address.port == PORT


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
