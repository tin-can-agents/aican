from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast, override

import anyio
from aican_echo_filter.ports import EchoFilter, EchoFilterAdapter
from aican_echo_filter.settings import HANDED
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_echo_filter_rapidfuzz.settings import Handed, RapidfuzzSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section

    from aican_echo_filter_rapidfuzz.recent_sayings import RecentSayings

ENGINE: Final = "aican_echo_filter_rapidfuzz.engine:opened_filter"


def _problems(error: ValidationError) -> list[Problem]:
    return [
        Problem(
            category=Category.COULD_NOT_START,
            message=detail["msg"],
            detail=".".join(str(part) for part in detail["loc"]),
        )
        for detail in error.errors(include_url=False, include_input=False, include_context=False)
    ]


class RapidfuzzEchoFilterAdapter(EchoFilterAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return RapidfuzzSettings.model_json_schema()

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = RapidfuzzSettings.model_validate({key: value for key, value in section.items() if key not in HANDED})
        except ValidationError as error:
            return _problems(error)
        return []

    @override
    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[EchoFilter]:
        handed = Handed.model_validate(dict(section))
        opening = cast(
            "Callable[[float, int, float, Callable[[], float]], RecentSayings]",
            await anyio.to_thread.run_sync(deferred, ENGINE),
        )
        yield opening(handed.window, handed.fewest_words, handed.likeness, context.clock)
