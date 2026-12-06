from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, override

import anyio
import httpx
from aican_audio.decoding import StreamDecoder
from aican_audio_source.audio import RATE, unreadable
from aican_audio_source.ports import AudioSource, AudioSourceAdapter
from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_audio_source_subsonic.availability import Availability
from aican_audio_source_subsonic.library import SubsonicLibrary
from aican_audio_source_subsonic.protocol import random_songs_query, transcoding_query
from aican_audio_source_subsonic.settings import SubsonicSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section


def _ready(context: Context) -> Callable[[], None]:
    def ready() -> None:
        anyio.from_thread.run(context.publish, Ready(brick=context.brick))

    return ready


def _failed(context: Context) -> Callable[[str], None]:
    def failed(reason: str) -> None:
        problem = Problem(
            category=Category.RECOVERING, message="the Subsonic server gave no song to play", detail=reason
        )
        anyio.from_thread.run(context.publish, Failed(brick=context.brick, problem=problem))

    return failed


class SubsonicAudioSourceAdapter(AudioSourceAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return SubsonicSettings.model_json_schema()

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = SubsonicSettings.model_validate(dict(section))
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
        settings = SubsonicSettings.model_validate(dict(section))
        return f"{settings.url.host}, as {settings.user}"

    @override
    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[AudioSource | None]:
        settings = SubsonicSettings.model_validate(dict(section))
        with httpx.Client(timeout=settings.timeout) as http:
            yield SubsonicLibrary(
                url=str(settings.url),
                user=settings.user,
                password=settings.password.get_secret_value(),
                filters=random_songs_query(
                    size=settings.batch,
                    genre=settings.genre,
                    from_year=settings.from_year,
                    to_year=settings.to_year,
                    music_folder_id=settings.music_folder_id,
                ),
                transcoding=transcoding_query(stream_format=settings.stream_format, max_bit_rate=settings.max_bit_rate),
                http=http,
                decode=StreamDecoder(timeout=settings.timeout, unreadable=unreadable),
                rate=RATE,
                availability=Availability(ready=_ready(context), failed=_failed(context)),
            )
