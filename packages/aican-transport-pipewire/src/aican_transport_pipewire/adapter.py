import sys
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Final, cast

import anyio.to_thread
from aican_kernel.discovery import deferred
from aican_kernel.events import Failed
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_transport_pipewire.library import LIBRARY, is_pipewire, jack_version
from aican_transport_pipewire.settings import PipeWireSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_transport.ports import Transport

type Opening = Callable[[PipeWireSettings, Context], AbstractAsyncContextManager[Transport]]

ENGINE: Final = "aican_transport_pipewire.device:opened_device"


def _missing(version: str | None) -> Problem:
    return Problem(
        category=Category.COULD_NOT_START,
        message=(
            "PipeWire's JACK interface is not available: install pipewire-jack, and make its libjack the one "
            "loaded, for example by starting the bridge with pw-jack"
        ),
        detail=f"{LIBRARY} not found" if version is None else f"{LIBRARY} is JACK {version}",
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PipeWireTransportAdapter:
    version: Callable[[], str | None] = field(default=partial(jack_version, LIBRARY))

    @property
    def schema(self) -> Schema:
        return PipeWireSettings.model_json_schema()

    def available(self) -> bool:
        return sys.platform == "linux" and is_pipewire(self.version())

    def problems(self, section: Section, /) -> list[Problem]:
        version = self.version()
        library = [] if is_pipewire(version) else [_missing(version)]
        try:
            _ = PipeWireSettings.model_validate(dict(section))
        except ValidationError as error:
            return library + [
                Problem(
                    category=Category.COULD_NOT_START,
                    message=detail["msg"],
                    detail=".".join(str(part) for part in detail["loc"]),
                )
                for detail in error.errors(include_url=False, include_input=False, include_context=False)
            ]
        return library

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Transport]:
        settings = PipeWireSettings.model_validate(dict(section))
        version = self.version()
        if not is_pipewire(version):
            problem = _missing(version)
            await context.publish(Failed(brick=context.brick, problem=problem))
            raise OSError(problem.message)
        opening = cast("Opening", await anyio.to_thread.run_sync(deferred, ENGINE))
        async with opening(settings, context) as transport:
            yield transport
