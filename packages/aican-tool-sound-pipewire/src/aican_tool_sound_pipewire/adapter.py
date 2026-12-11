import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio
from aican_kernel.problems import Category, Problem
from aican_tool_sound.entries import Entry
from pydantic import ValidationError

from aican_tool_sound_pipewire.domain.capture import Capture, source_of
from aican_tool_sound_pipewire.implementation.pipewire.recorders import Recorders, installed
from aican_tool_sound_pipewire.implementation.proc.orphans import stop_orphans
from aican_tool_sound_pipewire.settings import PipeWireSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_sound.ports import ToolSound

PROCESSES: Final = anyio.Path("/proc")
SETPRIV: Final = "setpriv"


def _capture(section: Section, guard: str) -> Capture:
    settings = PipeWireSettings.model_validate(dict(section))
    return Capture(
        guard=guard,
        program=settings.program,
        sink=settings.sink,
        description=settings.description,
        targets={Entry(name): target for name, target in settings.targets.items()},
        latency=settings.latency,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PipeWireToolSoundAdapter:
    processes: anyio.Path = PROCESSES
    guard: str = SETPRIV
    grace: float = 1.0
    poll: float = 0.05

    @property
    def schema(self) -> Schema:
        return PipeWireSettings.model_json_schema()

    def available(self) -> bool:
        return installed(PipeWireSettings().program, self.guard)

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
        return source_of(_capture(section, self.guard), entry)

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[ToolSound]:
        capture = _capture(section, self.guard)
        await stop_orphans(self.processes, capture, os.getuid(), grace=self.grace, poll=self.poll)
        recorders = Recorders(capture=capture, context=context, grace=self.grace)
        try:
            yield recorders
        finally:
            await recorders.closed()
