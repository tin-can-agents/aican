import logging
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.adapter import Context
from aican_kernel.discovery import Unfit, Unknown
from aican_speech.discovery import speech_adapter
from aican_speech.ports import SynthesisFailed
from aican_speech.settings import CACHE_DIRECTORY, GAIN, LANGUAGE_VOICE, POST_PROCESSING

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager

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
