from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from aican_kernel.problems import Category, Problem
from aican_tool_sound.ports import ToolSound, ToolSoundAdapter

from aican_tool_sound_none.settings import SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_sound.entries import Entry


@dataclass(frozen=True, slots=True)
class Sounds(ToolSound):
    chunks: tuple[bytes, ...] = ()

    @override
    async def heard(self, _entry: Entry, /) -> AsyncGenerator[bytes]:
        for chunk in self.chunks:
            yield chunk


class NoToolSoundAdapter(ToolSoundAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return SCHEMA

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="this tool sound has no setting", detail=key)
            for key in sorted(section)
        ]

    @override
    def output(self, _section: Section, _entry: Entry, /) -> str | None:
        return None

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolSound]:
        yield Sounds()
