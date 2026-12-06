from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, override

from aican_kernel.problems import Category, Problem
from aican_tool_sound.ports import ToolSound, ToolSoundAdapter

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "none",
    "description": "The settings of the tool sound that brings in no sound: it has none.",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}


@dataclass(frozen=True, slots=True)
class Sounds(ToolSound):
    chunks: tuple[bytes, ...] = ()

    @override
    async def heard(self) -> AsyncGenerator[bytes]:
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
    def output(self, _section: Section, /) -> str | None:
        return None

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolSound]:
        yield Sounds()
