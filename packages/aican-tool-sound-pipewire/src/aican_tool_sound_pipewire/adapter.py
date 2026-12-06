import logging
import os
import shutil
import subprocess
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.events import Failed
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_tool_sound_pipewire.command import SETPRIV, command
from aican_tool_sound_pipewire.framing import whole
from aican_tool_sound_pipewire.orphans import ended, orphans
from aican_tool_sound_pipewire.settings import PipeWireSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_sound.ports import ToolSound
    from anyio.abc import ByteReceiveStream, Process

logger = logging.getLogger(__name__)

PROCESSES: Final = anyio.Path("/proc")
GRACE: Final = 1.0
LAST_WORD: Final = 1.0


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


class Recorder:
    def __init__(self, *, process: Process, source: str, context: Context) -> None:
        self._process: Process = process
        self._source: str = source
        self._context: Context = context
        self._closed: bool = False

    def close(self) -> None:
        self._closed = True

    async def _failed(self, reason: str, code: int) -> None:
        logger.warning("the capture of the tools' sound ended with code %d: %s", code, reason)
        problem = Problem(
            category=Category.STOPPED_WHILE_RUNNING,
            message="the capture of the tools' sound ended",
            detail=f"code {code}: {reason}",
        )
        with anyio.move_on_after(LAST_WORD, shield=True):
            await self._context.publish(Failed(brick=self._context.brick, problem=problem))

    async def heard(self) -> AsyncGenerator[bytes]:
        if self._closed:
            return
        logger.info("capturing the tools' sound from %s", self._source)
        rest = b""
        async for chunk in cast("ByteReceiveStream", self._process.stdout):
            pcm, rest = whole(rest, chunk)
            if pcm:
                yield pcm
        if not self._closed:
            reason = (await _text(cast("ByteReceiveStream", self._process.stderr))).strip()
            await self._failed(reason, await self._process.wait())


class PipeWireToolSoundAdapter:
    @property
    def schema(self) -> Schema:
        return PipeWireSettings.model_json_schema()

    def available(self) -> bool:
        return shutil.which(PipeWireSettings().program) is not None and shutil.which(SETPRIV) is not None

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = PipeWireSettings.model_validate(dict(section))
        except ValidationError as error:
            return [
                Problem(
                    category=Category.COULD_NOT_START,
                    message=detail["msg"],
                    detail=".".join(str(part) for part in detail["loc"]),
                )
                for detail in error.errors(include_url=False, include_input=False, include_context=False)
            ]
        return []

    def output(self, section: Section, /) -> str | None:
        settings = PipeWireSettings.model_validate(dict(section))
        return settings.target or settings.sink

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[ToolSound]:
        settings = PipeWireSettings.model_validate(dict(section))
        if settings.target is None:
            for pid in await orphans(PROCESSES, settings, os.getuid()):
                logger.warning("stopping the orphaned recorder %d, which holds the output %s", pid, settings.sink)
                await ended(pid, GRACE)
        process = await anyio.open_process(
            command(settings), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        recorder = Recorder(process=process, source=settings.target or settings.sink, context=context)
        try:
            yield recorder
        finally:
            recorder.close()
            await _end(process, GRACE)
