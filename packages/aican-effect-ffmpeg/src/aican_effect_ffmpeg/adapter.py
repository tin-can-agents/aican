from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from aican_effect.audio import RATE
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_effect_ffmpeg.implementation.ffmpeg.effects import FfmpegEffects
from aican_effect_ffmpeg.settings import FfmpegSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_effect.ports import Effects
    from aican_kernel.adapter import Context, Schema, Section


class FfmpegEffectAdapter:
    @property
    def schema(self) -> Schema:
        return FfmpegSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = FfmpegSettings.model_validate(section)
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
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[Effects]:
        settings = FfmpegSettings.model_validate(section)
        yield FfmpegEffects(chain=tuple(each.link for each in settings.chain), rate=RATE)
