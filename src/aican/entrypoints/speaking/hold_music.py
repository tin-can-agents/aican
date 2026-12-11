import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from aican_audio_source import audio as contract
from aican_transport.audio import RATE

from aican.entrypoints.speaking.audio_source import location_of, opened_source
from aican.entrypoints.speaking.decoding import audio_of
from aican.entrypoints.speaking.effects import effected_frames
from aican.entrypoints.speaking.reading import Reader, reading_of
from aican.features.speaking.abilities.hold_music.implementation.hold_music import HoldMusic
from aican.features.speaking.domain.audio import Audio, AudioRefused

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context

    from aican.configuration.settings import HoldMusicSettings, StartupMusicSettings
    from aican.entrypoints.speaking.effects import Started
    from aican.features.speaking.abilities.hold_music.domain.ports import Speaker

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Read:
    reader: Reader
    started: Started

    def pick(self) -> Audio | AudioRefused:
        match self.reader.next():
            case None:
                return AudioRefused(reason="every track has played")
            case contract.AudioRefused(reason=reason):
                return AudioRefused(reason=reason)
            case track:
                audio = audio_of(track)
                return replace(audio, frames=effected_frames(audio.frames, self.started))


@asynccontextmanager
async def music_opened(
    source: HoldMusicSettings | StartupMusicSettings,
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
            source=Read(Reader(source=audio, reading=reading_of(source)), started),
            speaker=speaker,
            rate=RATE,
            fade_in=hold_music.fade_in,
            fade_out=hold_music.fade_out,
        )
