from contextlib import asynccontextmanager
from functools import partial
from typing import TYPE_CHECKING, override

from aican_audio.decoding import decode_audio
from aican_audio_source.audio import RATE, unreadable
from aican_audio_source.ports import AudioSource, AudioSourceAdapter
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_audio_source_folder.settings import FolderSettings
from aican_audio_source_folder.source import AudioFolder

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section


class FolderAudioSourceAdapter(AudioSourceAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return FolderSettings.model_json_schema()

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = FolderSettings.model_validate(dict(section))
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

    @override
    def location(self, section: Section, /) -> str:
        directories = FolderSettings.model_validate(dict(section)).directories
        return ", ".join(str(directory) for directory in directories)

    @override
    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[AudioSource | None]:
        settings = FolderSettings.model_validate(dict(section))
        yield AudioFolder(
            directories=settings.directories, decode=partial(decode_audio, unreadable=unreadable), rate=RATE
        )
