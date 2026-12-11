from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_acknowledgement_claude_code.implementation.claude_code.joinable import JoinableClaudeCode
from aican_acknowledgement_claude_code.settings import ClaudeCodeSettings, Wording, own, setup_of

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_acknowledgement.ports import Joinable
    from aican_kernel.adapter import Context, Schema, Section


@dataclass(frozen=True, slots=True)
class ClaudeCodeAcknowledgementAdapter:
    @property
    def schema(self) -> Schema:
        return ClaudeCodeSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = ClaudeCodeSettings.model_validate(own(section))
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
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Joinable]:
        settings = ClaudeCodeSettings.model_validate(own(section))
        yield JoinableClaudeCode(
            setup=setup_of(settings, Wording.model_validate(dict(section))),
            routed=frozenset(settings.routed),
            wait=settings.wait,
            clock=context.clock,
        )
