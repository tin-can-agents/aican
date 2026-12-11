from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem

from aican_local_control_none.implementation.log.unreachable import Unreachable
from aican_local_control_none.settings import SCHEMA, unknown

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_local_control.ports import LocalControl


@dataclass(frozen=True, slots=True)
class NoLocalControlAdapter:
    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="this local control has no setting", detail=key)
            for key in unknown(section)
        ]

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[LocalControl]:
        yield Unreachable()
