from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_telemetry_sink_opentelemetry.implementation.disk.state import directory_of
from aican_telemetry_sink_opentelemetry.settings import HandedSettings, OpenTelemetrySettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Mapping
    from contextlib import AbstractContextManager
    from pathlib import Path

    from aican_kernel.adapter import Context, Schema, Section
    from aican_telemetry_sink.ports import Telemetry

    from aican_telemetry_sink_opentelemetry.domain.severities import Severity

ENGINE: Final = "aican_telemetry_sink_opentelemetry.implementation.opentelemetry.engine:opened_telemetry"

type _Opening = Callable[
    [Callable[[], float], Path, int, Severity, Mapping[str, str | float | bool]], AbstractContextManager[Telemetry]
]


@dataclass(frozen=True, slots=True)
class OpenTelemetryAdapter:
    @property
    def schema(self) -> Schema:
        return OpenTelemetrySettings.model_json_schema()

    def available(self) -> bool:
        return True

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

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Telemetry]:
        settings = HandedSettings.model_validate(dict(section))
        opening = cast("_Opening", await anyio.to_thread.run_sync(deferred, ENGINE))
        directory = directory_of(settings.chosen_directory)
        with opening(context.clock, directory, settings.days, settings.minimum, settings.attributes) as telemetry:
            yield telemetry
