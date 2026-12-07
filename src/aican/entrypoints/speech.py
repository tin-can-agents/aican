import logging
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.adapter import Context
from aican_kernel.discovery import Unfit, Unknown
from aican_speech.discovery import speech_adapter
from aican_speech.ports import SynthesisFailed
from aican_speech.settings import CACHE_DIRECTORY, GAIN, LANGUAGE_VOICE, POST_PROCESSING, PROBE_SENTENCE

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_acknowledgement.ports import Prepare
    from aican_kernel.adapter import Publish
    from aican_speech.ports import SpeechAdapter, Synthesis

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import Settings

logger = logging.getLogger(__name__)
SPEECH_SYNTHESIS: Final = "speech_synthesis"


def adapter_of(settings: Settings) -> SpeechAdapter:
    chosen = settings.speech_synthesis.adapter
    match speech_adapter(chosen):
        case Unknown() | Unfit():
            message = f"the speech synthesis {chosen} is not an installed adapter"
            raise LookupError(message)
        case adapter:
            return adapter


def section_of(settings: Settings, language: LanguagePack) -> Mapping[str, object]:
    synthesis = settings.speech_synthesis
    own = cast("Mapping[str, object]", synthesis.tables().get(synthesis.adapter, {}))
    return {
        **own,
        GAIN: synthesis.gain,
        CACHE_DIRECTORY: str(synthesis.cache_directory),
        LANGUAGE_VOICE: language.voice,
        PROBE_SENTENCE: language.voice_lost,
        POST_PROCESSING: settings.post_processing.model_dump(mode="json"),
    }


def opened_speech(
    settings: Settings, language: LanguagePack, publish: Publish
) -> AbstractAsyncContextManager[Synthesis]:
    context = Context(brick=SPEECH_SYNTHESIS, clock=anyio.current_time, publish=publish)
    return adapter_of(settings).opened(section_of(settings, language), context)


def _no_voice(failed: SynthesisFailed) -> None:
    logger.warning("no voice for %r: %s", failed.sentence, failed.reason)


async def voice_of(synthesis: Synthesis, sentence: str) -> bytes | None:
    match await synthesis.whole(sentence):
        case SynthesisFailed() as failed:
            _no_voice(failed)
            return None
        case pcm:
            return pcm


async def voice_streamed(synthesis: Synthesis, sentence: str, hear: Callable[[bytes], Awaitable[None]]) -> bool:
    failed = await synthesis.stream(sentence, hear)
    if failed is not None:
        _no_voice(failed)
        return False
    return True


class Voices:
    def __init__(self, engine: Synthesis) -> None:
        self.engine: Synthesis = engine
        self.target: Synthesis = engine
        self.ready: bool = False
        self._followers: list[Prepare] = []
        self._lock: anyio.Lock = anyio.Lock()

    async def whole(self, sentence: str, /) -> bytes | None:
        return await voice_of(self.engine, sentence)

    async def _told(self, prepare: Prepare, voice: Synthesis) -> None:
        await prepare(voice, live=self.engine.fingerprint)

    async def prepare(self, voice: Synthesis, /) -> None:
        async with self._lock:
            for follower in tuple(self._followers):
                await self._told(follower, voice)

    async def refresh(self) -> None:
        if self.ready:
            await self.prepare(self.target)

    async def _caught_up(self, prepare: Prepare) -> None:
        async with self._lock:
            await self._told(prepare, self.engine)
            if self.target is not self.engine:
                await self._told(prepare, self.target)

    @asynccontextmanager
    async def following(self, prepare: Prepare, /) -> AsyncGenerator[None]:
        self._followers.append(prepare)
        try:
            if self.ready:
                await self._caught_up(prepare)
            yield
        finally:
            self._followers.remove(prepare)
