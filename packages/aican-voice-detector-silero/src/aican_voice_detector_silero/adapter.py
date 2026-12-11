from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.launches import Launch, unless_set
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_voice_detector_silero.settings import SileroSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section
    from aican_voice_detector.ports import VoiceDetector

ENGINE: Final = "aican_voice_detector_silero.implementation.onnx.engine:start"
LAUNCH: Final = Launch(prefix=(), variables=partial(unless_set, {"ORT_DISABLE_TELEMETRY": "1"}))


@dataclass(frozen=True, slots=True, kw_only=True)
class SileroVoiceDetectorAdapter:
    engine: Callable[[], object] = field(default=partial(deferred, ENGINE))

    @property
    def schema(self) -> Schema:
        return SileroSettings.model_json_schema()

    def available(self) -> bool:
        return True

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

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[VoiceDetector]:
        settings = SileroSettings.model_validate(dict(section))
        opening = cast("Callable[[str, str, float], VoiceDetector]", await anyio.to_thread.run_sync(self.engine))
        yield await anyio.to_thread.run_sync(opening, str(settings.url), settings.hash, settings.voice_probability)
