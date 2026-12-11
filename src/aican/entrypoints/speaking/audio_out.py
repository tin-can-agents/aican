import logging
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final

import anyio
from aican_kernel.adapter import Context

from aican.configuration.reload import hold_music_changed
from aican.entrypoints.lifecycle import Switched, published
from aican.entrypoints.speaking.effects import ChannelEffects, EffectedSound
from aican.entrypoints.speaking.hold_music import music_opened
from aican.entrypoints.speaking.tool_sound import KINDS, EntrySound
from aican.features.speaking.abilities.mix.domain.channels import Kind
from aican.features.speaking.abilities.relay_tools.implementation.relay_tools import relay_tools

if TYPE_CHECKING:
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.bus import Bus
    from aican_tool_sound.entries import Entry
    from aican_tool_sound.ports import ToolSound
    from anyio.abc import TaskGroup

    from aican.configuration.settings import Settings
    from aican.features.speaking.abilities.hold_music.implementation.hold_music import HoldMusic
    from aican.features.speaking.abilities.mix.implementation.player import Outlet, Player

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioOut:
    player: Player
    hold_music: Switched[HoldMusic | None]
    startup_music: HoldMusic | None
    effects: ChannelEffects
    tool_sound: ToolSound | None
    entries: tuple[Entry, ...]


HOLD_MUSIC: Final = "hold_music"
STARTUP_MUSIC: Final = "startup_music"


def hold_music_opening(
    settings: Settings, speaker: Outlet, effects: ChannelEffects, bus: Bus
) -> AbstractAsyncContextManager[HoldMusic | None]:
    context = Context(brick=HOLD_MUSIC, clock=anyio.current_time, publish=bus.publish)
    started = partial(effects.started, HOLD_MUSIC)
    opening = music_opened(settings.hold_music, settings.hold_music, speaker, started, context)
    return published(HOLD_MUSIC, opening, bus.publish)


def startup_music_opening(
    settings: Settings, speaker: Outlet, effects: ChannelEffects, bus: Bus
) -> AbstractAsyncContextManager[HoldMusic | None]:
    context = Context(brick=STARTUP_MUSIC, clock=anyio.current_time, publish=bus.publish)
    started = partial(effects.started, STARTUP_MUSIC)
    opening = music_opened(settings.hold_music.startup, settings.hold_music, speaker, started, context)
    return published(STARTUP_MUSIC, opening, bus.publish)


async def rebuilt_hold_music(audio_out: AudioOut, running: Settings, settings: Settings, bus: Bus) -> None:
    if not hold_music_changed(running, settings):
        return
    speaker = audio_out.player.output(Kind.HOLD_MUSIC)
    await audio_out.hold_music.switch(hold_music_opening(settings, speaker, audio_out.effects, bus))
    logger.info("hold music rebuilt: %s", settings.hold_music.adapter)


def fed_into_the_mix(tasks: TaskGroup, audio_out: AudioOut) -> None:
    if audio_out.tool_sound is not None:
        for entry in audio_out.entries:
            sound = EffectedSound(
                sound=EntrySound(sound=audio_out.tool_sound, entry=entry),
                started=partial(audio_out.effects.started, entry.value),
            )
            _ = tasks.start_soon(relay_tools, sound, audio_out.player.output(KINDS[entry]))
