from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_audio_source_stream.domain.stream import AudioStream
from aican_audio_source_stream.settings import StreamSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_audio_source.ports import AudioSource
    from aican_kernel.adapter import Context, Schema, Section


@dataclass(frozen=True, slots=True)
class StreamAudioSourceAdapter:
    @property
    def schema(self) -> Schema:
        return StreamSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = StreamSettings.model_validate(dict(section))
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
        return StreamSettings.model_validate(dict(section)).name

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[AudioSource]:
        settings = StreamSettings.model_validate(dict(section))
        yield AudioStream(location=str(settings.url), name=settings.name, timeout=settings.timeout)
