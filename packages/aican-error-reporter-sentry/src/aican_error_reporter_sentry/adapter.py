import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast, override

import anyio
from aican_error_reporter.ports import ErrorReporter, ErrorReporterAdapter
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem

from aican_error_reporter_sentry.settings import DSN, SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section

ENGINE: Final = "aican_error_reporter_sentry.engine:started"


@dataclass(frozen=True, slots=True)
class Reporting(ErrorReporter):
    to: str | None

    @property
    @override
    def destination(self) -> str | None:
        return self.to


class SentryErrorReporterAdapter(ErrorReporterAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return SCHEMA

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="Sentry has no setting here", detail=key)
            for key in sorted(section)
        ]

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ErrorReporter]:
        if not os.environ.get(DSN):
            yield Reporting(None)
            return
        started = cast("Callable[[], None]", await anyio.to_thread.run_sync(deferred, ENGINE))
        started()
        yield Reporting("Sentry")
