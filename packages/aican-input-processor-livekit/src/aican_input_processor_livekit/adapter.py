import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_input_processor_livekit.settings import LiveKitSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_input_processor.ports import DelayEstimator, InputProcessor
    from aican_kernel.adapter import Context, Schema, Section

logger = logging.getLogger(__name__)

CANCELLER: Final = "aican_input_processor_livekit.implementation.livekit.engine:opened_processor"
ESTIMATOR: Final = "aican_input_processor_livekit.implementation.pyroomacoustics.engine:opened_estimator"


def _problems(error: ValidationError) -> list[Problem]:
    return [
        Problem(
            category=Category.COULD_NOT_START,
            message=detail["msg"],
            detail=".".join(str(part) for part in detail["loc"]),
        )
        for detail in error.errors(include_url=False, include_input=False, include_context=False)
    ]


async def _estimator() -> DelayEstimator:
    opening = cast("Callable[[], DelayEstimator]", await anyio.to_thread.run_sync(deferred, ESTIMATOR))
    return opening()


@dataclass(frozen=True, slots=True)
class LiveKitInputProcessorAdapter:
    @property
    def schema(self) -> Schema:
        return LiveKitSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = LiveKitSettings.model_validate(dict(section))
        except ValidationError as error:
            return _problems(error)
        return []

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[InputProcessor]:
        settings = LiveKitSettings.model_validate(dict(section))
        opening = cast(
            "Callable[[float, DelayEstimator | None], InputProcessor]",
            await anyio.to_thread.run_sync(deferred, CANCELLER),
        )
        estimator = await _estimator() if settings.estimates_the_delay else None
        processor = opening(settings.stream_delay, estimator)
        logger.info("echo cancelled by LiveKit, the stream delay %.0f ms", settings.stream_delay * 1000)
        yield processor
