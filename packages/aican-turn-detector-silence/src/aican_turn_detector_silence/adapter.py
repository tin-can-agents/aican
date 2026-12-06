from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from aican_kernel.problems import Category, Problem
from aican_turn_detector.ports import TurnDetector, TurnDetectorAdapter

from aican_turn_detector_silence.settings import SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping

    from aican_kernel.adapter import Context, Schema, Section


@dataclass(frozen=True, slots=True)
class Silence:
    short_pause: None = None
    unfinished_silence: None = None
    threshold: None = None

    @property
    def attributes(self) -> Mapping[str, str | float | bool]:
        return {"aican.hearing.smart_turn": False}

    def probability(self, _pcm: bytes, _rate: int, /) -> float:
        return 0.0


class SilenceTurnDetectorAdapter(TurnDetectorAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return SCHEMA

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="this turn detector has no setting", detail=key)
            for key in sorted(section)
        ]

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[TurnDetector]:
        yield Silence()
