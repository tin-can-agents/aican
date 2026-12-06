from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, override

from aican_audio_source.ports import AudioSource, AudioSourceAdapter
from aican_kernel.problems import Category, Problem

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "none",
    "description": "The settings of the audio source that gives no audio: it has none.",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}


class NoAudioSourceAdapter(AudioSourceAdapter):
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
            Problem(category=Category.COULD_NOT_START, message="this audio source has no setting", detail=key)
            for key in sorted(section)
        ]

    @override
    def location(self, _section: Section, /) -> str:
        return "no audio"

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[AudioSource | None]:
        yield None
