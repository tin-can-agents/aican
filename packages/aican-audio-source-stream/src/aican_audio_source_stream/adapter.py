from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, override

from aican_audio.decoding import StreamDecoder
from aican_audio_source.audio import RATE, unreadable
from aican_audio_source.ports import AudioSource, AudioSourceAdapter
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_audio_source_stream.settings import StreamSettings
from aican_audio_source_stream.source import AudioStream

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section


class StreamAudioSourceAdapter(AudioSourceAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return StreamSettings.model_json_schema()

    @override
    def available(self) -> bool:
        return True

    @override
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

    @override
    def location(self, section: Section, /) -> str:
        url = StreamSettings.model_validate(dict(section)).url
        return f"{url.host}{url.path or ''}"

    @override
    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[AudioSource | None]:
        settings = StreamSettings.model_validate(dict(section))
        yield AudioStream(
            url=str(settings.url), decode=StreamDecoder(timeout=settings.timeout, unreadable=unreadable), rate=RATE
        )
