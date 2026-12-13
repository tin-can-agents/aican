from collections.abc import AsyncGenerator
from dataclasses import replace

import anyio
import pytest
from aican_tool_sound.entries import Entry
from aican_tool_sound.ports import ToolSound

from aican.entrypoints.speaking.audio_out import fed_into_the_mix, rebuilt_hold_music
from aican.entrypoints.speaking.effects import HOLD_MUSIC
from aican.features.speaking.abilities.mix.domain.channels import Kind
from tests.entrypoints.conftest import SOUND, SettingsOf, Wire

pytestmark = pytest.mark.anyio


class Ringing:
    async def heard(self, _entry: Entry, /) -> AsyncGenerator[bytes]:
        yield SOUND


@pytest.mark.parametrize(("adapter", "plays"), [("none", False), ("file", True)])
async def test_the_hold_music_is_the_one_of_the_settings_reloaded(
    wire: Wire, settings_of: SettingsOf, adapter: str, *, plays: bool
) -> None:
    async with wire(hold_music={"adapter": "file", "file": {"path": "hold.wav"}, "delay": 9.0}) as wired:
        loaded = settings_of(hold_music={"adapter": adapter, "file": {"path": "hold.wav"}, "fade_in": 3.0})
        await rebuilt_hold_music(wired.pipeline.audio_out, wired.settings, loaded, wired.bus)
        music = wired.pipeline.audio_out.music
        assert (HOLD_MUSIC in music.background.defaults, music.fading().rise) == (plays, 3.0)


async def test_a_reload_that_leaves_the_hold_music_keeps_it(wire: Wire, settings_of: SettingsOf) -> None:
    async with wire(hold_music={"adapter": "file", "file": {"path": "hold.wav"}}) as wired:
        background = wired.pipeline.audio_out.music.background
        before = background.defaults[HOLD_MUSIC]
        loaded = settings_of(hold_music={"adapter": "file", "file": {"path": "hold.wav"}, "delay": 9.0})
        await rebuilt_hold_music(wired.pipeline.audio_out, wired.settings, loaded, wired.bus)
        assert background.defaults[HOLD_MUSIC] is before


async def queued(wire: Wire, sound: ToolSound | None) -> bool:
    async with wire() as wired:
        audio_out = replace(wired.pipeline.audio_out, tool_sound=sound, entries=(Entry.ALARM,))
        async with anyio.create_task_group() as tasks:
            fed_into_the_mix(tasks, audio_out)
        return audio_out.player.queued(Kind.ALARM) > 0


@pytest.mark.parametrize(("sound", "heard"), [(Ringing(), True), (None, False)])
async def test_the_sound_of_the_tools_is_fed_into_the_mix_when_it_is_captured(
    wire: Wire, sound: ToolSound | None, *, heard: bool
) -> None:
    assert await queued(wire, sound) is heard
