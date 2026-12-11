from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import anyio
import httpx
from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_audio_source_subsonic.domain.protocol import random_songs_query, transcoding_query
from aican_audio_source_subsonic.implementation.http.availability import Availability
from aican_audio_source_subsonic.implementation.http.library import SubsonicLibrary
from aican_audio_source_subsonic.implementation.http.server import SubsonicServer
from aican_audio_source_subsonic.settings import SubsonicSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_audio_source.ports import AudioSource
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


@dataclass(frozen=True, slots=True)
class SubsonicAudioSourceAdapter:
    @property
    def schema(self) -> Schema:
        return SubsonicSettings.model_json_schema()

    def available(self) -> bool:
        return True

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

    def location(self, section: Section, /) -> str:
        settings = SubsonicSettings.model_validate(dict(section))
        return f"{settings.url.host}, as {settings.user}"

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[AudioSource]:
        settings = SubsonicSettings.model_validate(dict(section))
        with httpx.Client(timeout=settings.timeout) as http:
            yield SubsonicLibrary(
                server=SubsonicServer(
                    url=str(settings.url),
                    user=settings.user,
                    password=settings.password.get_secret_value(),
                    http=http,
                    availability=Availability(ready=_ready(context), failed=_failed(context)),
                ),
                playlist=settings.playlist,
                filters=random_songs_query(
                    size=settings.batch,
                    genre=settings.genre,
                    from_year=settings.from_year,
                    to_year=settings.to_year,
                    music_folder_id=settings.music_folder_id,
                ),
                transcoding=transcoding_query(stream_format=settings.stream_format, max_bit_rate=settings.max_bit_rate),
                timeout=settings.timeout,
            )
