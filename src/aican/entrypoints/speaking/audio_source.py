from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

from aican_audio_source import audio as contract
from aican_audio_source.discovery import audio_source_adapter
from aican_kernel.discovery import Unfit, Unknown

from aican.entrypoints.speaking.decoding import audio_of
from aican.features.speaking.domain.audio import Audio, AudioRefused

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_audio_source.ports import AudioSource, AudioSourceAdapter
    from aican_kernel.adapter import Context

    from aican.configuration.settings import AdaptedSection
    from aican.features.speaking.abilities.play_clip.domain.ports import Clips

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


@dataclass(frozen=True, slots=True, kw_only=True)
class ClipsOf:
    source: AudioSource | None

    def find(self, asked: str, /) -> Audio | AudioRefused:
        if self.source is None:
            return AudioRefused(reason=f"{asked} cannot be played: the clips have no audio source")
        match self.source.find(asked):
            case contract.AudioRefused(reason=reason):
                return AudioRefused(reason=reason)
            case contract.AudioAmbiguous(names=names):
                return AudioRefused(reason=f"{asked} names several files: {', '.join(names)}")
            case (track,):
                return audio_of(track)
            case tracks:
                return AudioRefused(reason=f"{asked} names {len(tracks)} files, a clip is one of them")


@asynccontextmanager
async def opened_clips(settings: AdaptedSection, context: Context) -> AsyncGenerator[Clips]:
    async with opened_source(settings, context) as source:
        yield ClipsOf(source=source)
