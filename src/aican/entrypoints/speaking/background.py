import logging
import secrets
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final

import anyio
from aican_audio_source import audio as contract
from aican_player.discovery import player_adapter
from aican_player.track import Fades
from aican_player.track import Track as PlayerTrack

from aican.entrypoints.adapters import adapter_of, context_of, section_of
from aican.entrypoints.lifecycle import Cut, draining_of, published, switched
from aican.entrypoints.speaking.audio_source import location_of, opened_source
from aican.entrypoints.speaking.effects import HOLD_MUSIC, STARTUP_MUSIC, ChannelEffects, effected_frames
from aican.features.speaking.abilities.background.domain.reading import Mode, Reading
from aican.features.speaking.abilities.background.implementation.background import Background, Reader
from aican.features.speaking.domain.audio import AudioRefused

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from contextlib import AbstractAsyncContextManager, AsyncExitStack

    from aican_audio_source.audio import Track
    from aican_audio_source.ports import AudioSource
    from aican_kernel.adapter import Publish
    from aican_player.ports import Player, Players
    from aican_player.track import Ended

    from aican.configuration.settings import (
        HoldMusicSettings,
        ListeningSettings,
        PlayerSettings,
        Settings,
        StartupMusicSettings,
    )
    from aican.entrypoints.lifecycle import Switched
    from aican.features.speaking.abilities.mix.implementation.player import Outlet

PLAYER: Final = "player"
LISTENING: Final = "listening"

logger = logging.getLogger(__name__)

type Found = contract.Tracks | contract.AudioRefused | contract.AudioAmbiguous
type SourceSwitch = Switched[AudioSource | None]


def drawn(tracks: tuple[Track, ...]) -> tuple[Track, ...]:
    return tuple(secrets.SystemRandom().sample(tracks, len(tracks)))


def reading_of(settings: HoldMusicSettings | StartupMusicSettings | ListeningSettings) -> Reading:
    return Reading(mode=Mode(settings.mode), repeat=settings.repeat)


async def asked_of(switch: SourceSwitch, ask: Callable[[AudioSource], Found]) -> Found:
    async def asking(source: AudioSource | None) -> Found:
        if source is None:
            return contract.AudioRefused(reason="no audio source is set")
        found = await anyio.to_thread.run_sync(ask, source)
        await anyio.lowlevel.checkpoint()
        return found

    match await switch.call(asking):
        case Cut():
            return contract.AudioRefused(reason="the audio source was replaced")
        case found:
            return found


def several(names: tuple[str, ...]) -> str:
    return f"several are named so: {', '.join(names)}"


@dataclass(frozen=True, slots=True, kw_only=True)
class Asked:
    switch: SourceSwitch
    ask: Callable[[AudioSource], Found]

    async def tracks(self) -> contract.Tracks | AudioRefused:
        match await asked_of(self.switch, self.ask):
            case contract.AudioRefused(reason=reason):
                return AudioRefused(reason=reason)
            case contract.AudioAmbiguous(names=names):
                return AudioRefused(reason=several(names))
            case tracks:
                return tracks


def whole(source: AudioSource) -> Found:
    return source.tracks()


def reader_of(name: str, switch: SourceSwitch, reading: Reading) -> Reader[Track]:
    return Reader(
        name=name.replace("_", " "),
        source=Asked(switch=switch, ask=whole),
        reading=reading,
        resumes=name == HOLD_MUSIC,
        draw=drawn,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Through:
    player: Player

    async def play(self, track: Track, /, *, rising: bool, resumed: bool) -> Ended:
        address = track.address
        given = PlayerTrack(location=address.location, shown=address.shown, live=track.live, timeout=track.timeout)
        return await self.player.play(given, rising=rising, resumed=resumed)

    async def pause(self) -> None:
        await self.player.pause()

    async def resume(self) -> None:
        await self.player.resume()


@dataclass(frozen=True, slots=True, kw_only=True)
class Sounding:
    outlet: Outlet
    effects: ChannelEffects

    def play(self, pcm: bytes, /) -> None:
        self.outlet.play(pcm)

    def stop(self) -> None:
        self.outlet.stop()

    def queued(self) -> int:
        return self.outlet.queued()

    def treated[U](self, frames: Iterator[bytes | U], /) -> Iterator[bytes | U]:
        return effected_frames(frames, partial(self.effects.started, HOLD_MUSIC))


@dataclass(slots=True, kw_only=True)
class Fading:
    fades: Fades

    def __call__(self) -> Fades:
        return self.fades


def fades_of(settings: HoldMusicSettings) -> Fades:
    return Fades(rise=settings.fade_in, fall=settings.fade_out)


@dataclass(frozen=True, slots=True, kw_only=True)
class Holding:
    background: Background[Track]
    name: str

    async def __call__(self) -> None:
        self.background.hold(self.name)
        await anyio.lowlevel.checkpoint()

    def fade(self) -> None:
        self.background.release(self.name)


@dataclass(frozen=True, slots=True, kw_only=True)
class Music:
    background: Background[Track]
    fading: Fading
    hold: SourceSwitch
    listening: SourceSwitch
    listening_reading: Reading

    def holding(self, name: str) -> Holding:
        return Holding(background=self.background, name=name)


def opened_players(settings: PlayerSettings, publish: Publish) -> AbstractAsyncContextManager[Players]:
    adapter = adapter_of(player_adapter, settings, PLAYER)
    return published(
        PLAYER,
        adapter.opened(section_of(settings), context_of(PLAYER, publish, partial(section_of, settings))),
        publish,
    )


def opened_music(
    name: str, settings: HoldMusicSettings | StartupMusicSettings | ListeningSettings, publish: Publish
) -> AbstractAsyncContextManager[AudioSource | None]:
    logger.info("%s: %s", name.replace("_", " "), location_of(settings))
    return published(name, opened_source(settings, context_of(name, publish, partial(section_of, settings))), publish)


def _reader(name: str, switch: SourceSwitch, reading: Reading) -> Reader[Track] | None:
    return None if switch.current is None else reader_of(name, switch, reading)


async def entered_music(
    adapters: AsyncExitStack, settings: Settings, outlet: Outlet, effects: ChannelEffects, publish: Publish
) -> Music:
    fading = Fading(fades=fades_of(settings.hold_music))
    players = await adapters.enter_async_context(opened_players(settings.player, publish))
    player = players.player(Sounding(outlet=outlet, effects=effects), fading)

    async def entered(name: str, section: HoldMusicSettings | StartupMusicSettings | ListeningSettings) -> SourceSwitch:
        return await adapters.enter_async_context(
            switched(opened_music(name, section, publish), draining_of(settings, name))
        )

    music = Music(
        background=Background(player=Through(player=player)),
        fading=fading,
        hold=await entered(HOLD_MUSIC, settings.hold_music),
        listening=await entered(LISTENING, settings.listening),
        listening_reading=reading_of(settings.listening),
    )
    startup = await entered(STARTUP_MUSIC, settings.hold_music.startup)
    reading = reading_of(settings.hold_music.startup)
    music.background.renew(STARTUP_MUSIC, _reader(STARTUP_MUSIC, startup, reading))
    music.background.renew(HOLD_MUSIC, _reader(HOLD_MUSIC, music.hold, reading_of(settings.hold_music)))
    return music


async def rebuilt_music(music: Music, settings: Settings, publish: Publish) -> None:
    music.fading.fades = fades_of(settings.hold_music)
    await music.hold.switch(opened_music(HOLD_MUSIC, settings.hold_music, publish))
    music.background.renew(HOLD_MUSIC, _reader(HOLD_MUSIC, music.hold, reading_of(settings.hold_music)))
    logger.info("hold music rebuilt: %s", settings.hold_music.adapter)
