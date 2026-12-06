from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast, override

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from aican_telemetry_sink.ports import TelemetrySinkAdapter
from pydantic import ValidationError

from aican_telemetry_sink_opentelemetry.settings import HandedSettings, OpenTelemetrySettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Mapping
    from contextlib import AbstractContextManager
    from pathlib import Path

    from aican_kernel.adapter import Context, Schema, Section
    from aican_telemetry_sink.ports import Telemetry

ENGINE: Final = "aican_telemetry_sink_opentelemetry.engine:opened_telemetry"

type _Opening = Callable[
    [Callable[[], float], Path, int, Mapping[str, str | float | bool]], AbstractContextManager[Telemetry]
]


class OpenTelemetryAdapter(TelemetrySinkAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return OpenTelemetrySettings.model_json_schema()

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = OpenTelemetrySettings.model_validate(dict(section))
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
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Telemetry]:
        settings = HandedSettings.model_validate(dict(section))
        opening = cast("_Opening", await anyio.to_thread.run_sync(deferred, ENGINE))
        kept = 0 if settings.retention == "forever" else settings.retention
        with opening(context.clock, settings.directory, kept, settings.attributes) as telemetry:
            yield telemetry
