from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, override

from aican_kernel.problems import Category, Problem
from aican_recording.ports import RecordingAdapter

from aican_recording_none.settings import SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_recording.ports import Takes


class NoRecordingAdapter(RecordingAdapter):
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
            Problem(category=Category.COULD_NOT_START, message="this recording has no setting", detail=key)
            for key in sorted(section)
        ]

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[Takes | None]:
        yield None
