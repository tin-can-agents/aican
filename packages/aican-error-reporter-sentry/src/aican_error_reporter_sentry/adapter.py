import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem

from aican_error_reporter_sentry.domain.reporting import reporting
from aican_error_reporter_sentry.settings import DSN, SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_error_reporter.ports import ErrorReporter
    from aican_kernel.adapter import Context, Schema, Section

ENGINE: Final = "aican_error_reporter_sentry.implementation.sentry.engine:started"


@dataclass(frozen=True, slots=True)
class SentryErrorReporterAdapter:
    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="Sentry has no setting here", detail=key)
            for key in sorted(section)
        ]

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ErrorReporter]:
        reports = reporting(os.environ.get(DSN))
        if reports.destination is not None:
            started = cast("Callable[[], None]", await anyio.to_thread.run_sync(deferred, ENGINE))
            started()
        yield reports
