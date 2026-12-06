from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

from aican_audio_source.audio import AudioRefused
from aican_audio_source.discovery import audio_source_adapter
from aican_kernel.discovery import Unfit, Unknown

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_audio_source.ports import AudioSource, AudioSourceAdapter
    from aican_kernel.adapter import Context

    from aican.configuration.settings import AdaptedSection

CLIP_SOURCE: Final = "clip_source"


def adapter_of(settings: AdaptedSection) -> AudioSourceAdapter:
    match audio_source_adapter(settings.adapter):
        case Unknown() | Unfit():
            message = f"the audio source {settings.adapter} is not an installed adapter"
            raise LookupError(message)
        case adapter:
            return adapter


def section_of(settings: AdaptedSection) -> Mapping[str, object]:
    return cast("Mapping[str, object]", settings.tables().get(settings.adapter, {}))


def location_of(settings: AdaptedSection) -> str:
    return adapter_of(settings).location(section_of(settings))


def opened_source(settings: AdaptedSection, context: Context) -> AbstractAsyncContextManager[AudioSource | None]:
    return adapter_of(settings).opened(section_of(settings), context)


@dataclass(frozen=True, slots=True)
class NoClips:
    def find(self, asked: str, /) -> AudioRefused:
        return AudioRefused(reason=f"{asked} cannot be played: the clips have no audio source")

    def pick(self) -> AudioRefused:
        return AudioRefused(reason="the clips have no audio source")


@asynccontextmanager
async def opened_clips(settings: AdaptedSection, context: Context) -> AsyncGenerator[AudioSource]:
    async with opened_source(settings, context) as source:
        yield NoClips() if source is None else source
