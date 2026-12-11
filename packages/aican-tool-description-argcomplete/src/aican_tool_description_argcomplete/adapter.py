from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem
from aican_tool_description.ports import Misdeclared
from pydantic import ValidationError

from aican_tool_description_argcomplete.implementation.program.argcomplete import Argcomplete
from aican_tool_description_argcomplete.settings import ArgcompleteSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_description.ports import Keys, ToolDescription
    from aican_tool_description.tools import Access, Presented, Tool


@dataclass(frozen=True, slots=True, kw_only=True)
class ArgcompleteToolDescriptionAdapter:
    @property
    def schema(self) -> Schema:
        return ArgcompleteSettings.model_json_schema()

    @property
    def tool_schema(self) -> Schema:
        return {"properties": {}}

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = ArgcompleteSettings.model_validate(dict(section))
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

    def declared(self, keys: Keys, /) -> Keys | Misdeclared:
        problems = tuple(
            Problem(category=Category.COULD_NOT_START, message="argcomplete reads no such key", detail=key)
            for key in sorted(keys)
        )
        return Misdeclared(problems=problems) if problems else {}

    def presented(self, _tool: Tool, /) -> Presented | None:
        return None

    def access(self, _tool: Tool, /) -> Access | None:
        return None

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[ToolDescription]:
        settings = ArgcompleteSettings.model_validate(dict(section))
        yield Argcomplete(timeout=settings.timeout, depth=settings.depth, largest=settings.largest)
