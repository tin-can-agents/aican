from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.launches import Launch, unless_set
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_transcriber_faster_whisper.implementation.bus.recognizer import Reporting
from aican_transcriber_faster_whisper.implementation.cuda.libraries import cuda_variables
from aican_transcriber_faster_whisper.settings import FasterWhisperSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Coroutine

    from aican_kernel.adapter import Context, Schema, Section
    from aican_kernel.launches import Environment
    from aican_transcriber.ports import Transcriber

    from aican_transcriber_faster_whisper.implementation.bus.recognizer import Recognizer

ENGINE: Final = "aican_transcriber_faster_whisper.implementation.whisper.engine:start"
RUNTIME: Final = {"ORT_DISABLE_TELEMETRY": "1"}


def _variables(environment: Environment, /) -> Environment:
    return {**cuda_variables(environment), **unless_set(RUNTIME, environment)}


LAUNCH: Final = Launch(prefix=(), variables=_variables)


@dataclass(frozen=True, slots=True, kw_only=True)
class FasterWhisperRecognizerAdapter:
    engine: Callable[[], object] = field(default=partial(deferred, ENGINE))

    @property
    def schema(self) -> Schema:
        return FasterWhisperSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = FasterWhisperSettings.model_validate(dict(section))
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
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Transcriber]:
        settings = FasterWhisperSettings.model_validate(dict(section))
        loading = cast("Callable[..., Coroutine[None, None, Recognizer]]", await anyio.to_thread.run_sync(self.engine))
        recognizer = await loading(
            settings.model, revision=settings.revision, device=settings.device, compute_type=settings.compute_type
        )
        yield Reporting(recognizer=recognizer, context=context, model=settings.model)
