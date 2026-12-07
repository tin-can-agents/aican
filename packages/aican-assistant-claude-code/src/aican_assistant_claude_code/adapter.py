from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_assistant_claude_code.settings import ClaudeCodeSettings
from aican_assistant_claude_code.stop_file import StopFile

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping

    from aican_assistant.ports import AssistantPeer, Bridge, Converse
    from aican_kernel.adapter import Context, Schema, Section

ENGINE: Final = "aican_assistant_claude_code.engine:served"
RELOADABLE: Final = frozenset({"unanswered_after"})


class _Served(Protocol):
    async def __call__(
        self,
        settings: ClaudeCodeSettings,
        bridge: Bridge,
        converse: Converse,
        *,
        stdin: anyio.AsyncFile[str] | None,
        stdout: anyio.AsyncFile[str] | None,
    ) -> None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaudeCodePeer:
    settings: ClaudeCodeSettings
    served: _Served
    stdin: anyio.AsyncFile[str] | None = None
    stdout: anyio.AsyncFile[str] | None = None

    @property
    def unanswered_after(self) -> float:
        return self.settings.unanswered_after

    @property
    def attributes(self) -> Mapping[str, str]:
        return {
            "aican.claude.model": self.settings.model or "default",
            "aican.claude.subagent_model": self.settings.subagent_model or "default",
        }

    @property
    def tool_refusal(self) -> StopFile:
        return StopFile(self.settings.stop_flag)

    async def serve(self, bridge: Bridge, converse: Converse, /) -> None:
        await self.served(self.settings, bridge, converse, stdin=self.stdin, stdout=self.stdout)


@dataclass(frozen=True, slots=True)
class ClaudeCodeAssistantAdapter:
    @property
    def schema(self) -> Schema:
        return ClaudeCodeSettings.model_json_schema()

    @property
    def reloadable(self) -> frozenset[str]:
        return RELOADABLE

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = ClaudeCodeSettings.model_validate(dict(section))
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
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[AssistantPeer]:
        served = cast("_Served", await anyio.to_thread.run_sync(deferred, ENGINE))
        yield ClaudeCodePeer(settings=ClaudeCodeSettings.model_validate(dict(section)), served=served)
