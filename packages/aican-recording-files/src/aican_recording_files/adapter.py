import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_recording_files.domain.streams import described, kept_streams
from aican_recording_files.implementation.clock.wall_clock import wall_clock
from aican_recording_files.implementation.disk.state import directory_of
from aican_recording_files.implementation.disk.wav_files import WavFiles
from aican_recording_files.settings import FilesSettings, HandedSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_recording.ports import Takes

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class FilesRecordingAdapter:
    @property
    def schema(self) -> Schema:
        return FilesSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = FilesSettings.model_validate(dict(section))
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

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Takes]:
        settings = HandedSettings.model_validate(dict(section))
        directory = directory_of(settings.chosen_directory)
        streams = kept_streams(heard=settings.heard, played=settings.played)
        logger.info("recording %s to %s", described(streams), directory)
        yield WavFiles(
            directory=directory,
            streams=streams,
            jitter=settings.jitter,
            wall=wall_clock(context.clock, time.time),
            kept=settings.days,
        )
