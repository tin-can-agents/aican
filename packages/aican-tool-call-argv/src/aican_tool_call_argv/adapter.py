from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_tool_call_argv.domain.program import argv_of
from aican_tool_call_argv.implementation.process.program import ProgramCalls
from aican_tool_call_argv.settings import ArgvSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_call.ports import Action, ToolCalls
    from aican_tool_call.standards import Standard


@dataclass(frozen=True, slots=True, kw_only=True)
class ArgvToolCallAdapter:
    @property
    def schema(self) -> Schema:
        return ArgvSettings.model_json_schema()

    @property
    def standards(self) -> tuple[Standard, ...]:
        return ()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = ArgvSettings.model_validate(dict(section))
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

    def runs(self, action: Action, /) -> bool:
        return argv_of(action) is not None

    def answers(self, _action: Action, /) -> bool:
        return False

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[ToolCalls]:
        settings = ArgvSettings.model_validate(dict(section))
        yield ProgramCalls(timeout=settings.timeout)
