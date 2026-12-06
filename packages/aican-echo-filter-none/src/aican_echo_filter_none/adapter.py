from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from aican_echo_filter.ports import EchoFilter, EchoFilterAdapter
from aican_echo_filter.settings import HANDED
from aican_kernel.problems import Category, Problem

from aican_echo_filter_none.settings import SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section


@dataclass(frozen=True, slots=True)
class Unfiltered:
    def said(self, _sentence: str, _at: float, /) -> None:
        return None

    def echoes(self, _words: str, /) -> bool:
        return False


class NoEchoFilterAdapter(EchoFilterAdapter):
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
            Problem(category=Category.COULD_NOT_START, message="this echo filter has no setting", detail=key)
            for key in sorted(section.keys() - HANDED)
        ]

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[EchoFilter]:
        yield Unfiltered()
