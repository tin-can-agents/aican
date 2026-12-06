from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, override

from aican_audio_source.ports import AudioSource, AudioSourceAdapter
from aican_kernel.problems import Category, Problem

from aican_audio_source_none.settings import SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section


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
