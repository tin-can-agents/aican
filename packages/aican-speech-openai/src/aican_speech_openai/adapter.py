from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING

import anyio
from aican_kernel.problems import Category, Problem
from aican_speech.audio import RATE
from pydantic import ValidationError

from aican_speech_openai.implementation.bus.readiness import Announcer
from aican_speech_openai.implementation.disk.cache import Clips
from aican_speech_openai.implementation.http.client import client, health_answers
from aican_speech_openai.implementation.http.speech import (
    ONCE_FAILED,
    ONCE_LOST,
    WHILE_STARTING,
    OpenAICompatibleSpeech,
    Unshaped,
)
from aican_speech_openai.implementation.process.local_server import LOCAL, LocalServer
from aican_speech_openai.settings import Handed, OpenAISettings, handed, own

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable, Coroutine

    from aican_kernel.adapter import Context, Schema, Section
    from aican_speech.ports import Synthesis

    from aican_speech_openai.implementation.http.client import Connect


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


async def _not_launched() -> None:
    return None


async def _launched(local: LocalServer, answering: Callable[[], Awaitable[bool]]) -> str | None:
    if await answering():
        return None
    return await local.start() or await local.up()


async def _until_ready(
    asking: Callable[[float], Coroutine[None, None, None]],
    launching: Callable[[], Awaitable[str | None]],
    announcer: Announcer,
) -> None:
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(asking, WHILE_STARTING)
        reason = await launching()
        if reason is None:
            return
        await announcer.not_started(reason)
        tasks.cancel_scope.cancel()
    await asking(ONCE_FAILED)


async def _followed(
    asking: Callable[[float], Coroutine[None, None, None]],
    launching: Callable[[], Awaitable[str | None]],
    announcer: Announcer,
) -> None:
    await _until_ready(asking, launching, announcer)
    while True:
        await announcer.until_lost()
        await asking(ONCE_LOST)


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenAISpeechAdapter:
    local: LocalServer = field(default_factory=lambda: LOCAL)
    connect: Connect = client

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
            self.connect(settings.url, timeout=settings.timeout, connect_timeout=settings.connect_timeout) as http,
            anyio.create_task_group() as tasks,
        ):
            speech = OpenAICompatibleSpeech(
                client=http,
                model=settings.model,
                voice=settings.voice or given.language_voice,
                shaping=Unshaped(),
                rate=RATE,
                first_audio_timeout=settings.first_audio_timeout,
                readiness=announcer,
                clips=Clips(directory=given.cache_directory),
            )
            answering = partial(health_answers, http, settings.health) if settings.health else _unasked
            _ = tasks.start_soon(
                _followed,
                partial(speech.announce, settings.health, given.probe_sentence),
                partial(_launched, self.local, answering) if settings.launches else _not_launched,
                announcer,
            )
            try:
                yield speech
            finally:
                tasks.cancel_scope.cancel()
