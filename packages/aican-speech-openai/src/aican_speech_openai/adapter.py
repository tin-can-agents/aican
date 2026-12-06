from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import anyio
from aican_kernel.events import Starting, Stopped
from aican_kernel.problems import Category, Problem
from aican_speech.audio import RATE
from aican_speech.settings import HANDED
from pydantic import ValidationError

from aican_speech_openai.effects import Compression, FfmpegEffects
from aican_speech_openai.readiness import Readiness
from aican_speech_openai.settings import Handed, OpenAISettings, PostProcessing
from aican_speech_openai.speech import OpenAICompatibleSpeech, client

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_speech.ports import Synthesis

LAST_WORD = 1.0


def _own(section: Section) -> dict[str, object]:
    return {key: value for key, value in section.items() if key not in HANDED}


def _compression(post_processing: PostProcessing) -> Compression | None:
    compressor = post_processing.compressor
    if not compressor.enabled:
        return None
    return Compression(
        threshold=compressor.threshold,
        ratio=compressor.ratio,
        attack=compressor.attack,
        release=compressor.release,
        makeup=compressor.makeup,
    )


def _problems(error: ValidationError) -> list[Problem]:
    return [
        Problem(
            category=Category.COULD_NOT_START,
            message=detail["msg"],
            detail=".".join(str(part) for part in detail["loc"]),
        )
        for detail in error.errors(include_url=False, include_input=False, include_context=False)
    ]


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenAISpeechAdapter:
    @property
    def schema(self) -> Schema:
        return OpenAISettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = OpenAISettings.model_validate(_own(section))
        except ValidationError as error:
            return _problems(error)
        return []

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Synthesis]:
        own = OpenAISettings.model_validate(_own(section))
        handed = Handed.model_validate({key: value for key, value in section.items() if key in HANDED})
        readiness = Readiness(context.brick, context.publish)
        await context.publish(Starting(brick=context.brick))
        try:
            async with (
                client(own.url, timeout=own.timeout, connect_timeout=own.connect_timeout) as http,
                anyio.create_task_group() as tasks,
            ):
                speech = OpenAICompatibleSpeech(
                    client=http,
                    model=own.model,
                    voice=own.voice or handed.language_voice,
                    gain=handed.gain,
                    post_processing=FfmpegEffects(
                        speed=handed.post_processing.speed, compression=_compression(handed.post_processing)
                    ),
                    rate=RATE,
                    first_audio_timeout=own.first_audio_timeout,
                    readiness=readiness,
                    cache_directory=handed.cache_directory,
                )
                _ = tasks.start_soon(speech.announce, own.health)
                try:
                    yield speech
                finally:
                    tasks.cancel_scope.cancel()
        finally:
            with anyio.move_on_after(LAST_WORD, shield=True):
                await context.publish(Stopped(brick=context.brick))
