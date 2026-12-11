from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem
from aican_tool_launch.targets import Refused
from pydantic import ValidationError

from aican_tool_launch_gio.domain.entry import NotAnEntry, entry_of, targets_of
from aican_tool_launch_gio.implementation.process.launcher import GioLaunch
from aican_tool_launch_gio.settings import GioSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_launch.ports import Action, ToolLaunch


@dataclass(frozen=True, slots=True, kw_only=True)
class GioToolLaunchAdapter:
    program: str = "gio"

    @property
    def schema(self) -> Schema:
        return GioSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = GioSettings.model_validate(dict(section))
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
        return not isinstance(entry_of(action), NotAnEntry)

    def targets(self, action: Action, arguments: Mapping[str, object], /) -> tuple[str, ...] | Refused:
        entry = entry_of(action)
        if isinstance(entry, NotAnEntry):
            return Refused(reason="this command launches no desktop entry")
        return targets_of(entry, arguments)

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[ToolLaunch]:
        settings = GioSettings.model_validate(dict(section))
        yield GioLaunch(timeout=settings.timeout, program=self.program)
