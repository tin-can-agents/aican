from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast, override

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from aican_transcriber.ports import Transcriber, TranscriberAdapter
from pydantic import ValidationError

from aican_transcriber_faster_whisper.recognizer import Reporting
from aican_transcriber_faster_whisper.settings import FasterWhisperSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Coroutine

    from aican_kernel.adapter import Context, Schema, Section

    from aican_transcriber_faster_whisper.engine import FasterWhisper

ENGINE: Final = "aican_transcriber_faster_whisper.engine:load_whisper"


class FasterWhisperRecognizerAdapter(TranscriberAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return FasterWhisperSettings.model_json_schema()

    @override
    def available(self) -> bool:
        return True

    @override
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

    @override
    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Transcriber]:
        settings = FasterWhisperSettings.model_validate(dict(section))
        loading = cast(
            "Callable[..., Coroutine[None, None, FasterWhisper]]", await anyio.to_thread.run_sync(deferred, ENGINE)
        )
        recognizer = await loading(
            settings.model, revision=settings.revision, device=settings.device, compute_type=settings.compute_type
        )
        yield Reporting(recognizer=recognizer, context=context, model=settings.model)
