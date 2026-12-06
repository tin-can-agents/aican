from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast, override

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from aican_voice_detector.ports import VoiceDetector, VoiceDetectorAdapter
from pydantic import ValidationError

from aican_voice_detector_silero.settings import SileroSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section

    from aican_voice_detector_silero.engine import SileroDetector

ENGINE: Final = "aican_voice_detector_silero.engine:opened_detector"


class SileroVoiceDetectorAdapter(VoiceDetectorAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return SileroSettings.model_json_schema()

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = SileroSettings.model_validate(dict(section))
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
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[VoiceDetector]:
        settings = SileroSettings.model_validate(dict(section))
        opening = cast("Callable[[str, str, float], SileroDetector]", await anyio.to_thread.run_sync(deferred, ENGINE))
        yield await anyio.to_thread.run_sync(opening, str(settings.url), settings.hash, settings.voice_probability)
