from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem

from aican_grammar_hassil.settings import SCHEMA, unknown

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_grammar.ports import Grammar
    from aican_kernel.adapter import Context, Schema, Section

ENGINE: Final = "aican_grammar_hassil.implementation.hassil.engine:opened_grammar"


@dataclass(frozen=True, slots=True)
class HassilGrammarAdapter:
    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="this grammar has no setting", detail=key)
            for key in unknown(section)
        ]

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[Grammar]:
        opening = cast("Callable[[], Grammar]", await anyio.to_thread.run_sync(deferred, ENGINE))
        yield opening()
