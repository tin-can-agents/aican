from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_player_mpris.settings import MprisSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Context, Schema, Section
    from aican_player.ports import Players

ENGINE: Final = "aican_player_mpris.implementation.dbus.engine:opened_players"


@dataclass(frozen=True, slots=True, kw_only=True)
class MprisPlayerAdapter:
    address: str | None = None

    @property
    def schema(self) -> Schema:
        return MprisSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = MprisSettings.model_validate(dict(section))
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
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[Players]:
        settings = MprisSettings.model_validate(dict(section))
        opening = cast(
            "Callable[[str | None, str, float], AbstractAsyncContextManager[Players]]",
            await anyio.to_thread.run_sync(deferred, ENGINE),
        )
        async with opening(self.address, settings.name, settings.patience) as players:
            yield players
