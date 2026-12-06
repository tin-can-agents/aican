from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast, override

import anyio
from aican_grammar.ports import Grammar, GrammarAdapter
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem

from aican_grammar_hassil.settings import SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section

ENGINE: Final = "aican_grammar_hassil.engine:opened_grammar"


class HassilGrammarAdapter(GrammarAdapter):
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
            Problem(category=Category.COULD_NOT_START, message="this grammar has no setting", detail=key)
            for key in sorted(section)
        ]

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[Grammar]:
        opening = cast("Callable[[], Grammar]", await anyio.to_thread.run_sync(deferred, ENGINE))
        yield opening()
