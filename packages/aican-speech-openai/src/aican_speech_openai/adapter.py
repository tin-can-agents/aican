from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING

import anyio
from aican_kernel.problems import Category, Problem
from aican_speech.audio import RATE
from pydantic import ValidationError

from aican_speech_openai.domain.compression import Compression, compression
from aican_speech_openai.implementation.bus.readiness import Announcer
from aican_speech_openai.implementation.disk.cache import Clips
from aican_speech_openai.implementation.ffmpeg.effects import FfmpegEffects
from aican_speech_openai.implementation.http.client import client, health_answers
from aican_speech_openai.implementation.http.speech import OpenAICompatibleSpeech
from aican_speech_openai.implementation.process.local_server import LOCAL, LocalServer
from aican_speech_openai.settings import Handed, OpenAISettings, PostProcessing, handed, own

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable

    from aican_kernel.adapter import Context, Schema, Section
    from aican_speech.ports import Synthesis


def _compression(post_processing: PostProcessing) -> Compression | None:
    compressor = post_processing.compressor
    levels = Compression(
        threshold=compressor.threshold,
        ratio=compressor.ratio,
        attack=compressor.attack,
        release=compressor.release,
        makeup=compressor.makeup,
    )
    return compression(enabled=compressor.enabled, levels=levels)


def _problems(error: ValidationError) -> list[Problem]:
    return [
        Problem(
            category=Category.COULD_NOT_START,
            message=detail["msg"],
            detail=".".join(str(part) for part in detail["loc"]),
        )
        for detail in error.errors(include_url=False, include_input=False, include_context=False)
    ]


async def _unasked() -> bool:
    return False


async def _launch(local: LocalServer, answering: Callable[[], Awaitable[bool]], announcer: Announcer) -> None:
    if await answering():
        return
    reason = await local.start()
    if reason is not None:
        await announcer.not_started(reason)


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenAISpeechAdapter:
    local: LocalServer = field(default_factory=lambda: LOCAL)

    @property
    def schema(self) -> Schema:
        return OpenAISettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = OpenAISettings.model_validate(own(section))
        except ValidationError as error:
            return _problems(error)
        return []

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Synthesis]:
        settings = OpenAISettings.model_validate(own(section))
        given = Handed.model_validate(handed(section))
        announcer = Announcer(context.brick, context.publish)
        held = self.local.held(launch=settings.launches) if settings.here else nullcontext()
        async with (
            held,
            client(settings.url, timeout=settings.timeout, connect_timeout=settings.connect_timeout) as http,
            anyio.create_task_group() as tasks,
        ):
            speech = OpenAICompatibleSpeech(
                client=http,
                model=settings.model,
                voice=settings.voice or given.language_voice,
                gain=given.gain,
                post_processing=FfmpegEffects(
                    speed=given.post_processing.speed, compression=_compression(given.post_processing)
                ),
                rate=RATE,
                first_audio_timeout=settings.first_audio_timeout,
                readiness=announcer,
                clips=Clips(directory=given.cache_directory),
            )
            _ = tasks.start_soon(speech.announce, settings.health, given.probe_sentence)
            if settings.launches:
                answering = partial(health_answers, http, settings.health) if settings.health else _unasked
                _ = tasks.start_soon(_launch, self.local, answering, announcer)
            try:
                yield speech
            finally:
                tasks.cancel_scope.cancel()
