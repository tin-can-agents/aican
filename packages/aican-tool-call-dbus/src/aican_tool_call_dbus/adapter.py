from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_tool_call_dbus.domain.actions import answers, known
from aican_tool_call_dbus.domain.standards import STANDARDS
from aican_tool_call_dbus.settings import DbusSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_call.ports import Action, ToolCalls
    from aican_tool_call.standards import Standard

ENGINE: Final = "aican_tool_call_dbus.implementation.dbus.engine:SessionBus"


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusToolCallAdapter:
    address: str | None = None

    @property
    def schema(self) -> Schema:
        return DbusSettings.model_json_schema()

    @property
    def standards(self) -> tuple[Standard, ...]:
        return STANDARDS

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = DbusSettings.model_validate(dict(section))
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
        return known(action) is not None

    def answers(self, action: Action, /) -> bool:
        return answers(action)

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[ToolCalls]:
        settings = DbusSettings.model_validate(dict(section))
        bus = cast("Callable[..., ToolCalls]", await anyio.to_thread.run_sync(deferred, ENGINE))
        yield bus(timeout=settings.timeout, address=self.address)
