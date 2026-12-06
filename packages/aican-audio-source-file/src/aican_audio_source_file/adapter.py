from contextlib import asynccontextmanager
from functools import partial
from typing import TYPE_CHECKING, override

from aican_audio.decoding import decode_audio
from aican_audio_source.audio import RATE, unreadable
from aican_audio_source.ports import AudioSource, AudioSourceAdapter
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_audio_source_file.settings import FileSettings
from aican_audio_source_file.source import AudioFile

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section


class FileAudioSourceAdapter(AudioSourceAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return FileSettings.model_json_schema()

    @override
    def available(self) -> bool:
        return True

    @override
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

    @override
    def location(self, section: Section, /) -> str:
        return str(FileSettings.model_validate(dict(section)).path)

    @override
    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[AudioSource | None]:
        settings = FileSettings.model_validate(dict(section))
        yield AudioFile(path=settings.path, decode=partial(decode_audio, unreadable=unreadable), rate=RATE)
