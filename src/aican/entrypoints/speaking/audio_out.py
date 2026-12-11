from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from aican.configuration.reload import hold_music_changed
from aican.entrypoints.speaking.background import rebuilt_music
from aican.entrypoints.speaking.effects import EffectedSound
from aican.entrypoints.speaking.tool_sound import KINDS, EntrySound
from aican.features.speaking.abilities.relay_tools.implementation.relay_tools import relay_tools

if TYPE_CHECKING:
    from aican_kernel.bus import Bus
    from aican_tool_sound.entries import Entry
    from aican_tool_sound.ports import ToolSound
    from anyio.abc import TaskGroup

    from aican.configuration.settings import Settings
    from aican.entrypoints.speaking.background import Music
    from aican.entrypoints.speaking.effects import ChannelEffects
    from aican.features.speaking.abilities.mix.implementation.player import Player


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioOut:
    player: Player
    music: Music
    effects: ChannelEffects
    tool_sound: ToolSound | None
    entries: tuple[Entry, ...]


async def rebuilt_hold_music(audio_out: AudioOut, running: Settings, settings: Settings, bus: Bus) -> None:
    if hold_music_changed(running, settings):
        await rebuilt_music(audio_out.music, settings, bus.publish)


def fed_into_the_mix(tasks: TaskGroup, audio_out: AudioOut) -> None:
    if audio_out.tool_sound is not None:
        for entry in audio_out.entries:
            sound = EffectedSound(
                sound=EntrySound(sound=audio_out.tool_sound, entry=entry),
                started=partial(audio_out.effects.started, entry.value),
            )
            _ = tasks.start_soon(relay_tools, sound, audio_out.player.output(KINDS[entry]))
