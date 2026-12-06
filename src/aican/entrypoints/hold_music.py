import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_audio_source import audio as contract
from aican_audio_source.audio import RATE

from aican.entrypoints.audio_source import location_of, opened_source
from aican.features.speaking.abilities.hold_music.domain.audio import Audio, AudioRefused, AudioUnreadable
from aican.features.speaking.abilities.hold_music.implementation.hold_music import HoldMusic

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Iterator

    from aican_audio_source.ports import AudioSource as ContractSource
    from aican_kernel.adapter import Context

    from aican.configuration.settings import AdaptedSection, HoldMusicSettings
    from aican.features.speaking.abilities.hold_music.domain.ports import Speaker

logger = logging.getLogger(__name__)


def _frames(frames: Iterator[bytes | contract.AudioUnreadable]) -> Iterator[bytes | AudioUnreadable]:
    for frame in frames:
        match frame:
            case contract.AudioUnreadable(reason=reason):
                yield AudioUnreadable(reason=reason)
            case pcm:
                yield pcm


@dataclass(frozen=True, slots=True)
class Translated:
    source: ContractSource

    def pick(self) -> Audio | AudioRefused:
        match self.source.pick():
            case contract.AudioRefused(reason=reason):
                return AudioRefused(reason=reason)
            case picked:
                return Audio(name=picked.name, frames=_frames(picked.frames), live=picked.live)


@asynccontextmanager
async def music_opened(
    source: AdaptedSection, hold_music: HoldMusicSettings, speaker: Speaker, context: Context, name: str
) -> AsyncGenerator[HoldMusic | None]:
    async with opened_source(source, context) as audio:
        if audio is None:
            yield None
            return
        logger.info("%s ready: %s", name, location_of(source))
        yield HoldMusic(
            source=Translated(audio),
            speaker=speaker,
            rate=RATE,
            volume=hold_music.volume,
            fade_in=hold_music.fade_in,
            fade_out=hold_music.fade_out,
        )
