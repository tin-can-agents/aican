from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem

from aican_player_builtin.implementation.ffmpeg.player import FfmpegPlayers
from aican_player_builtin.settings import SCHEMA, unknown

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_player.ports import Players


@dataclass(frozen=True, slots=True)
class BuiltinPlayerAdapter:
    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="this player has no setting", detail=key)
            for key in unknown(section)
        ]

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[Players]:
        yield FfmpegPlayers()
