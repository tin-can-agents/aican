import logging
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING, override

from aican_kernel.problems import Category, Problem
from aican_recording.ports import RecordingAdapter, Stream
from pydantic import ValidationError

from aican_recording_files.settings import FilesSettings, HandedSettings
from aican_recording_files.wav_files import WavFiles

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section
    from aican_recording.ports import Takes

logger = logging.getLogger(__name__)


def wall_clock(clock: Callable[[], float], now: Callable[[], float]) -> Callable[[float], datetime]:
    offset = now() - clock()

    def wall(at: float) -> datetime:
        return datetime.fromtimestamp(at + offset, tz=UTC).astimezone()

    return wall


class FilesRecordingAdapter(RecordingAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return FilesSettings.model_json_schema()

    @override
    def available(self) -> bool:
        return True

    @override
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

    @override
    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Takes]:
        settings = HandedSettings.model_validate(dict(section))
        chosen = ((Stream.HEARD, settings.heard), (Stream.PLAYED, settings.played))
        streams = frozenset(stream for stream, kept in chosen if kept)
        named = ", ".join(sorted(stream.value for stream in streams)) or "nothing"
        logger.info("recording %s to %s", named, settings.directory)
        yield WavFiles(
            directory=settings.directory,
            streams=streams,
            jitter=settings.jitter,
            wall=wall_clock(context.clock, time.time),
            kept=None if settings.retention == "forever" else settings.retention,
        )
