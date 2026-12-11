from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from aican_audio.pcm import SAMPLE_BYTES

from aican.features.conversation.domain.turn_taking import Event, PlaybackPaused, PlaybackResumed
from aican.features.speaking.abilities.mix.domain.channels import UNTREATED, Kind, Pausing, Treatment, channels
from aican.features.speaking.abilities.mix.domain.ducking import DuckingRules
from aican.features.speaking.abilities.mix.domain.levels import FIXED, Direction, Trim
from aican.features.speaking.abilities.mix.domain.mixing import Mix, empty_mix

if TYPE_CHECKING:
    from collections.abc import Mapping

    from anyio.streams.memory import MemoryObjectSendStream

    from aican.configuration.settings import (
        ChannelSettings,
        ChannelsSettings,
        DuckingSettings,
        Settings,
        ToolSoundSettings,
        VoiceChannelSettings,
    )
    from aican.features.speaking.abilities.mix.domain.channels import Channel
    from aican.features.speaking.abilities.mix.domain.played import Pause
    from aican.features.speaking.abilities.mix.domain.ports import Hushes, Pauses
    from aican.features.speaking.abilities.mix.implementation.player import Player


def _samples(seconds: float, rate: int) -> int:
    return max(1, round(seconds * rate))


def ducking_of(settings: DuckingSettings, rate: int) -> DuckingRules:
    return DuckingRules(
        lowered=settings.lowered,
        drop=_samples(settings.drop, rate),
        fade=_samples(settings.fade, rate),
        quiet=round(settings.quiet * rate),
        rise=_samples(settings.rise, rate),
    )


def held_of(settings: ToolSoundSettings, rate: int) -> int:
    return _samples(settings.held, rate) * SAMPLE_BYTES


PAUSINGS: Final[Mapping[str, Pausing]] = {
    "passes": Pausing.PASSES,
    "waits": Pausing.WAITS,
    "goes_on_unheard": Pausing.GOES_ON_UNHEARD,
}


def _treatment(settings: ChannelSettings) -> Treatment:
    return Treatment(gain=settings.gain, pausing=PAUSINGS[settings.during_pause], trim=FIXED)


def _voice(settings: VoiceChannelSettings) -> Treatment:
    trim = Trim(step=settings.step, ceiling=settings.ceiling, floor=settings.floor)
    return Treatment(gain=settings.gain, pausing=PAUSINGS[settings.during_pause], trim=trim)


def channels_of(settings: ChannelsSettings) -> Mapping[Kind, Channel]:
    return channels(
        {
            Kind.VOICE: _voice(settings.voice),
            Kind.SIGNAL: UNTREATED[Kind.SIGNAL],
            Kind.ALARM: _treatment(settings.alarm),
            Kind.NOTIFICATION: _treatment(settings.notification),
            Kind.CLIP: _treatment(settings.clip),
            Kind.PROGRAMS: _treatment(settings.programs),
            Kind.HOLD_MUSIC: _treatment(settings.hold_music),
        }
    )


def mix_of(settings: Settings, rate: int) -> Mix:
    return empty_mix(
        channels=channels_of(settings.channels),
        ducking=ducking_of(settings.ducking, rate),
        held=held_of(settings.tool_sound, rate),
    )


@dataclass(slots=True, kw_only=True)
class Levels:
    player: Player | None

    def __call__(self, channel: str, /, *, louder: bool) -> bool:
        if self.player is None:
            return False
        return self.player.trim(Kind[channel.upper()], Direction.LOUDER if louder else Direction.SOFTER)


def told_hushes(hushes: MemoryObjectSendStream[frozenset[str]]) -> Hushes:
    def tell(hushed: frozenset[Kind], /) -> None:
        hushes.send_nowait(frozenset(kind.name.lower() for kind in hushed))

    return tell


def told_pauses(events: MemoryObjectSendStream[Event]) -> Pauses:
    def tell(pause: Pause, /) -> None:
        events.send_nowait(PlaybackPaused(at=pause.at) if pause.paused else PlaybackResumed(at=pause.at))

    return tell
