from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_audio_source_file.domain.file import AudioFile
from aican_audio_source_file.settings import FileSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_audio_source.ports import AudioSource
    from aican_kernel.adapter import Context, Schema, Section


@dataclass(frozen=True, slots=True)
class FileAudioSourceAdapter:
    @property
    def schema(self) -> Schema:
        return FileSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = FileSettings.model_validate(dict(section))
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
        return str(FileSettings.model_validate(dict(section)).path)

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[AudioSource]:
        settings = FileSettings.model_validate(dict(section))
        yield AudioFile(path=str(settings.path))
