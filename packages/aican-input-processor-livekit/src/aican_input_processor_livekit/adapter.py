import logging
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast, override

import anyio
from aican_input_processor.ports import InputProcessor, InputProcessorAdapter
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_input_processor_livekit.settings import LiveKitSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section

    from aican_input_processor_livekit.engine import LiveKitEchoCancellation

logger = logging.getLogger(__name__)

ENGINE: Final = "aican_input_processor_livekit.engine:opened_processor"


def _problems(error: ValidationError) -> list[Problem]:
    return [
        Problem(
            category=Category.COULD_NOT_START,
            message=detail["msg"],
            detail=".".join(str(part) for part in detail["loc"]),
        )
        for detail in error.errors(include_url=False, include_input=False, include_context=False)
    ]


class LiveKitInputProcessorAdapter(InputProcessorAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return LiveKitSettings.model_json_schema()

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = LiveKitSettings.model_validate(dict(section))
        except ValidationError as error:
            return _problems(error)
        return []

    @override
    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[InputProcessor]:
        settings = LiveKitSettings.model_validate(dict(section))
        opening = cast("Callable[..., LiveKitEchoCancellation]", await anyio.to_thread.run_sync(deferred, ENGINE))
        processor = opening(settings.stream_delay, estimating=settings.delay_estimator == "pyroomacoustics")
        logger.info("echo cancelled by LiveKit, the stream delay %.0f ms", settings.stream_delay * 1000)
        yield processor
