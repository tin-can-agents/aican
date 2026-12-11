import logging
import shutil
import subprocess
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.events import Failed
from aican_kernel.problems import Category, Problem

from aican_tool_sound_pipewire.domain.capture import command, source_of
from aican_tool_sound_pipewire.domain.framing import whole

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context
    from aican_tool_sound.entries import Entry
    from anyio.abc import ByteReceiveStream, Process

    from aican_tool_sound_pipewire.domain.capture import Capture

logger = logging.getLogger(__name__)

LAST_WORD: Final = 1.0


def installed(*programs: str) -> bool:
    return all(shutil.which(program) is not None for program in programs)


async def _text(stream: ByteReceiveStream) -> str:
    return b"".join([chunk async for chunk in stream]).decode(errors="replace")


async def _end(process: Process, grace: float) -> None:
    with anyio.CancelScope(shield=True):
        if process.returncode is None:
            process.terminate()
            with anyio.move_on_after(grace):
                _ = await process.wait()
        if process.returncode is None:
            process.kill()
        await process.aclose()


class Recorders:
    def __init__(self, *, capture: Capture, context: Context, grace: float) -> None:
        self._capture: Capture = capture
        self._context: Context = context
        self._grace: float = grace
        self._running: list[Process] = []
        self._closed: bool = False

    async def closed(self) -> None:
        self._closed = True
        while self._running:
            await _end(self._running.pop(), self._grace)

    async def _failed(self, category: Category, message: str, detail: str) -> None:
        logger.warning("%s: %s", message, detail)
        problem = Problem(category=category, message=message, detail=detail)
        with anyio.move_on_after(LAST_WORD, shield=True):
            await self._context.publish(Failed(brick=self._context.brick, problem=problem))

    async def heard(self, entry: Entry, /) -> AsyncGenerator[bytes]:
        if self._closed:
            return
        try:
            process = await anyio.open_process(
                command(self._capture, entry), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE
            )
        except OSError as error:
            await self._failed(
                Category.COULD_NOT_START, f"the capture of the {entry.value} could not start", str(error)
            )
            return
        self._running.append(process)
        try:
            async for pcm in self._captured(process, entry):
                yield pcm
        finally:
            if process in self._running:
                self._running.remove(process)
                await _end(process, self._grace)

    async def _captured(self, process: Process, entry: Entry) -> AsyncGenerator[bytes]:
        logger.info("capturing the %s from %s", entry.value, source_of(self._capture, entry))
        rest = b""
        async for chunk in cast("ByteReceiveStream", process.stdout):
            pcm, rest = whole(rest, chunk)
            if pcm:
                yield pcm
        if not self._closed:
            reason = (await _text(cast("ByteReceiveStream", process.stderr))).strip()
            code = await process.wait()
            await self._failed(
                Category.STOPPED_WHILE_RUNNING, f"the capture of the {entry.value} ended", f"code {code}: {reason}"
            )
