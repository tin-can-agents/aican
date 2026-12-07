import logging
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING

import anyio
from aican_kernel.events import Failed, Starting, Stopped
from aican_kernel.problems import Category, Problem
from aican_speech.audio import RATE
from aican_speech.settings import HANDED
from pydantic import ValidationError

from aican_speech_openai.effects import Compression, FfmpegEffects
from aican_speech_openai.local_server import LOCAL, LocalServer, served_here
from aican_speech_openai.readiness import Readiness
from aican_speech_openai.settings import Handed, OpenAISettings, PostProcessing
from aican_speech_openai.speech import OpenAICompatibleSpeech, client, health_answers

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable

    from aican_kernel.adapter import Context, Schema, Section
    from aican_speech.ports import Synthesis

logger = logging.getLogger(__name__)

LAST_WORD = 1.0
NOT_STARTED = "the local speech server could not be started"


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


async def _unasked() -> bool:
    return False


async def _launch(local: LocalServer, answering: Callable[[], Awaitable[bool]], context: Context) -> None:
    if await answering():
        return
    reason = await local.start()
    if reason is None:
        return
    logger.warning("%s: %s", NOT_STARTED, reason)
    problem = Problem(category=Category.COULD_NOT_START, message=NOT_STARTED, detail=reason)
    await context.publish(Failed(brick=context.brick, problem=problem))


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
        held = self.local.held(launch=own.launches) if served_here(own.url) else nullcontext()
        try:
            async with (
                held,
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
                _ = tasks.start_soon(speech.announce, own.health, handed.probe_sentence)
                if own.launches:
                    answering = partial(health_answers, http, own.health) if own.health else _unasked
                    _ = tasks.start_soon(_launch, self.local, answering, context)
                try:
                    yield speech
                finally:
                    tasks.cancel_scope.cancel()
        finally:
            with anyio.move_on_after(LAST_WORD, shield=True):
                await context.publish(Stopped(brick=context.brick))
