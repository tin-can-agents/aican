from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem

from aican_echo_filter_none.domain.unfiltered import Unfiltered
from aican_echo_filter_none.settings import SCHEMA, unknown

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_echo_filter.ports import EchoFilter
    from aican_kernel.adapter import Context, Schema, Section


@dataclass(frozen=True, slots=True)
class NoEchoFilterAdapter:
    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="this echo filter has no setting", detail=key)
            for key in unknown(section)
        ]

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[EchoFilter]:
        yield Unfiltered()
