from collections.abc import AsyncGenerator
from dataclasses import replace

import anyio
import pytest
from aican_kernel.bus import Bus
from aican_tool_sound.entries import Entry
from aican_tool_sound.ports import ToolSound

from aican.entrypoints.speaking.audio_out import fed_into_the_mix, rebuilt_hold_music, startup_music_opening
from aican.features.speaking.abilities.hold_music.implementation.hold_music import HoldMusic
from aican.features.speaking.abilities.mix.domain.channels import Kind
from tests.entrypoints.conftest import SOUND, SettingsOf, Wire

pytestmark = pytest.mark.anyio

FROM_FILE: dict[str, object] = {"adapter": "file"}


class Ringing:
    async def heard(self, _entry: Entry, /) -> AsyncGenerator[bytes]:
        yield SOUND


async def test_the_startup_music_is_the_one_of_its_own_section(wire: Wire) -> None:
    async with wire(hold_music={"adapter": "none", "startup": FROM_FILE}) as wired:
        audio_out = wired.pipeline.audio_out
        speaker = audio_out.player.output(Kind.HOLD_MUSIC)
        async with startup_music_opening(wired.settings, speaker, audio_out.effects, Bus(buffer=8)) as music:
            assert isinstance(music, HoldMusic)


@pytest.mark.parametrize(("adapter", "plays"), [("none", False), ("file", True)])
async def test_the_hold_music_is_the_one_of_the_settings_reloaded(
    wire: Wire, settings_of: SettingsOf, adapter: str, *, plays: bool
) -> None:
    async with wire() as wired:
        audio_out = wired.pipeline.audio_out
        await rebuilt_hold_music(audio_out, wired.settings, settings_of(hold_music={"adapter": adapter}), wired.bus)
        assert isinstance(audio_out.hold_music.current, HoldMusic) is plays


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
