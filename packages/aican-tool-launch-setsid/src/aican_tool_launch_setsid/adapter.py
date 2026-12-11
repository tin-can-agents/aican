from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem
from aican_tool_launch.targets import given_targets
from pydantic import ValidationError

from aican_tool_launch_setsid.domain.program import program_of
from aican_tool_launch_setsid.implementation.process.launcher import SetsidLaunch
from aican_tool_launch_setsid.settings import SetsidSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_launch.ports import Action, ToolLaunch
    from aican_tool_launch.targets import Refused


@dataclass(frozen=True, slots=True, kw_only=True)
class SetsidToolLaunchAdapter:
    program: str = "setsid"

    @property
    def schema(self) -> Schema:
        return SetsidSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = SetsidSettings.model_validate(dict(section))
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
        return bool(program_of(action))

    def targets(self, _action: Action, arguments: Mapping[str, object], /) -> tuple[str, ...] | Refused:
        return given_targets(arguments)

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[ToolLaunch]:
        settings = SetsidSettings.model_validate(dict(section))
        yield SetsidLaunch(timeout=settings.timeout, program=self.program)
