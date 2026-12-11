from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_audio_source_folder.implementation.disk.folder import AudioFolder
from aican_audio_source_folder.settings import FolderSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_audio_source.ports import AudioSource
    from aican_kernel.adapter import Context, Schema, Section


@dataclass(frozen=True, slots=True)
class FolderAudioSourceAdapter:
    @property
    def schema(self) -> Schema:
        return FolderSettings.model_json_schema()

    def available(self) -> bool:
        return True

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

    def location(self, section: Section, /) -> str:
        directories = FolderSettings.model_validate(dict(section)).directories
        return ", ".join(str(directory) for directory in directories)

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[AudioSource]:
        settings = FolderSettings.model_validate(dict(section))
        yield AudioFolder(directories=settings.directories, subfolders=settings.subfolders)
