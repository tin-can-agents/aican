from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_audio_source_playlist.implementation.disk.playlists import Playlists
from aican_audio_source_playlist.settings import PlaylistSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_audio_source.ports import AudioSource
    from aican_kernel.adapter import Context, Schema, Section


@dataclass(frozen=True, slots=True)
class PlaylistAudioSourceAdapter:
    @property
    def schema(self) -> Schema:
        return PlaylistSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = PlaylistSettings.model_validate(dict(section))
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
        return str(PlaylistSettings.model_validate(dict(section)).path)

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[AudioSource]:
        settings = PlaylistSettings.model_validate(dict(section))
        yield Playlists(path=settings.path, timeout=settings.timeout)
