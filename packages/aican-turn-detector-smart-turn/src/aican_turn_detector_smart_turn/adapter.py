from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast, override

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from aican_turn_detector.ports import TurnDetector, TurnDetectorAdapter
from pydantic import ValidationError

from aican_turn_detector_smart_turn.settings import SmartTurnSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section

    from aican_turn_detector_smart_turn.engine import SmartTurnDetector

ENGINE: Final = "aican_turn_detector_smart_turn.engine:opened_detector"


class SmartTurnDetectorAdapter(TurnDetectorAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return SmartTurnSettings.model_json_schema()

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = SmartTurnSettings.model_validate(dict(section))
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
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[TurnDetector]:
        settings = SmartTurnSettings.model_validate(dict(section))
        opening = cast(
            "Callable[[SmartTurnSettings], SmartTurnDetector]", await anyio.to_thread.run_sync(deferred, ENGINE)
        )
        yield await anyio.to_thread.run_sync(opening, settings)
