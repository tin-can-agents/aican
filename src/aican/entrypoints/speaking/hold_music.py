import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_audio_source import audio as contract
from aican_audio_source.audio import RATE

from aican.entrypoints.speaking.audio_source import location_of, opened_source
from aican.entrypoints.speaking.effects import effected_frames
from aican.features.speaking.abilities.hold_music.domain.audio import Audio, AudioRefused, AudioUnreadable
from aican.features.speaking.abilities.hold_music.implementation.hold_music import HoldMusic

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Iterator

    from aican_audio_source.ports import AudioSource as ContractSource
    from aican_kernel.adapter import Context

    from aican.configuration.settings import AdaptedSection, HoldMusicSettings
    from aican.entrypoints.speaking.effects import Started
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
    started: Started

    def pick(self) -> Audio | AudioRefused:
        match self.source.pick():
            case contract.AudioRefused(reason=reason):
                return AudioRefused(reason=reason)
            case picked:
                return Audio(
                    name=picked.name, frames=effected_frames(_frames(picked.frames), self.started), live=picked.live
                )


@asynccontextmanager
async def music_opened(
    source: AdaptedSection,
    hold_music: HoldMusicSettings,
    speaker: Speaker,
    started: Started,
    context: Context,
) -> AsyncGenerator[HoldMusic | None]:
    async with opened_source(source, context) as audio:
        if audio is None:
            yield None
            return
        logger.info("%s ready: %s", context.brick.replace("_", " "), location_of(source))
        yield HoldMusic(
            source=Translated(audio, started),
            speaker=speaker,
            rate=RATE,
            fade_in=hold_music.fade_in,
            fade_out=hold_music.fade_out,
        )
