from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem

from aican_tool_sound_none.implementation.memory.sounds import Sounds
from aican_tool_sound_none.settings import SCHEMA, unknown

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_sound.entries import Entry
    from aican_tool_sound.ports import ToolSound


@dataclass(frozen=True, slots=True)
class NoToolSoundAdapter:
    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="this tool sound has no setting", detail=key)
            for key in unknown(section)
        ]

    def output(self, _section: Section, _entry: Entry, /) -> str | None:
        return None

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolSound]:
        yield Sounds()
