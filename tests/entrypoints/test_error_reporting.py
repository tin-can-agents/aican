from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

import pytest
from aican_error_reporter.ports import ErrorReporterAdapter
from aican_kernel.bus import Bus
from aican_kernel.discovery import Unknown

from aican.entrypoints.error_reporting import reporting_errors

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_error_reporter.ports import ErrorReporter
    from aican_kernel.adapter import Context, Schema, Section
    from aican_kernel.problems import Problem

pytestmark = pytest.mark.anyio


@dataclass(frozen=True)
class Reporting:
    destination: str | None


@dataclass(frozen=True)
class Adapter(ErrorReporterAdapter):
    to: str | None

    @property
    @override
    def schema(self) -> Schema:
        return {}

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ErrorReporter]:
        yield Reporting(self.to)


ADAPTERS = {"somewhere": Adapter("somewhere else"), "silent": Adapter(None)}


def find(name: str) -> Adapter | Unknown:
    return ADAPTERS.get(name) or Unknown(name=name, known=())


async def logged_while_reporting(caplog: pytest.LogCaptureFixture, *names: str) -> list[str]:
    caplog.set_level("INFO")
    async with reporting_errors(Bus(buffer=8).publish, lambda: names, find):
        return [record.getMessage() for record in caplog.records]


async def test_each_destination_of_the_errors_is_told(caplog: pytest.LogCaptureFixture) -> None:
    assert await logged_while_reporting(caplog, "somewhere", "silent") == ["errors reported to somewhere else"]


async def test_a_name_that_builds_no_error_reporter_is_warned_about(caplog: pytest.LogCaptureFixture) -> None:
    assert await logged_while_reporting(caplog, "gone") == [
        "the error reporter gone is not an adapter: no error goes there"
    ]


async def test_the_installed_error_reporters_are_entered() -> None:
    async with reporting_errors(Bus(buffer=8).publish):
        pass
