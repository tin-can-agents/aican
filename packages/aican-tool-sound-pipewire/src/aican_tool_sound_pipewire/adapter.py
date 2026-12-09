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

from aican_tool_sound_pipewire.command import SETPRIV, command, created, sink_of, target_of
from aican_tool_sound_pipewire.framing import whole
from aican_tool_sound_pipewire.orphans import ended, orphans
from aican_tool_sound_pipewire.settings import PipeWireSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_sound.entries import Entry
    from aican_tool_sound.ports import ToolSound
    from anyio.abc import ByteReceiveStream, Process

logger = logging.getLogger(__name__)

PROCESSES: Final = anyio.Path("/proc")
GRACE: Final = 1.0
POLL: Final = 0.05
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


class Recorders:
    def __init__(self, *, settings: PipeWireSettings, context: Context) -> None:
        self._settings: PipeWireSettings = settings
        self._context: Context = context
        self._running: list[Process] = []
        self._closed: bool = False

    async def closed(self) -> None:
        self._closed = True
        while self._running:
            await _end(self._running.pop(), GRACE)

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
                command(self._settings, entry), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE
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
                await _end(process, GRACE)

    async def _captured(self, process: Process, entry: Entry) -> AsyncGenerator[bytes]:
        source = target_of(self._settings, entry) or sink_of(self._settings, entry)
        logger.info("capturing the %s from %s", entry.value, source)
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

    def output(self, section: Section, entry: Entry, /) -> str | None:
        settings = PipeWireSettings.model_validate(dict(section))
        return target_of(settings, entry) or sink_of(settings, entry)

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[ToolSound]:
        settings = PipeWireSettings.model_validate(dict(section))
        if created(settings):
            for pid in await orphans(PROCESSES, settings, os.getuid()):
                logger.warning("stopping the orphaned recorder %d, which holds an output of the bridge", pid)
                await ended(pid, grace=GRACE, poll=POLL)
        recorders = Recorders(settings=settings, context=context)
        try:
            yield recorders
        finally:
            await recorders.closed()
