from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_agent_output_file.implementation.disk.file import AppendedFile
from aican_agent_output_file.settings import FileSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_agent_output.ports import AgentOutput
    from aican_kernel.adapter import Context, Schema, Section


@dataclass(frozen=True, slots=True)
class FileAgentOutputAdapter:
    @property
    def schema(self) -> Schema:
        return FileSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = FileSettings.model_validate(dict(section))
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

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[AgentOutput]:
        yield AppendedFile(FileSettings.model_validate(dict(section)).path)
