from array import array
from collections.abc import AsyncGenerator, Mapping
from dataclasses import dataclass
from typing import Final

import pytest
from aican_tool_sound.entries import Entry

from aican.entrypoints.speaking.tool_sound import KINDS, EntrySound
from aican.features.speaking.abilities.mix.domain.channels import Kind, Pausing, Treatment, channels
from aican.features.speaking.abilities.mix.domain.ducking import DuckingRules
from aican.features.speaking.abilities.mix.domain.levels import FIXED
from aican.features.speaking.abilities.mix.domain.mixing import empty_mix
from aican.features.speaking.abilities.mix.implementation.player import Player
from aican.features.speaking.abilities.relay_tools.implementation.relay_tools import relay_tools

pytestmark = pytest.mark.anyio

SONG: Final = 100
RING: Final = 1000
BEEP: Final = 500
LONG: Final = 400
FRAME: Final = 4
FRAMES: Final = 8
RULES: Final = DuckingRules(lowered=0.3, drop=1, fade=10**9, quiet=0, rise=1)
TREATMENTS: Final = {
    Kind.SIGNAL: Treatment(gain=1.0, pausing=Pausing.PASSES, trim=FIXED),
    Kind.VOICE: Treatment(gain=1.0, pausing=Pausing.WAITS, trim=FIXED),
    Kind.ALARM: Treatment(gain=1.0, pausing=Pausing.PASSES, trim=FIXED),
    Kind.NOTIFICATION: Treatment(gain=1.0, pausing=Pausing.WAITS, trim=FIXED),
    Kind.CLIP: Treatment(gain=1.0, pausing=Pausing.WAITS, trim=FIXED),
    Kind.PROGRAMS: Treatment(gain=1.0, pausing=Pausing.GOES_ON_UNHEARD, trim=FIXED),
    Kind.HOLD_MUSIC: Treatment(gain=1.0, pausing=Pausing.WAITS, trim=FIXED),
}


def at_16_bits(summed: bytes, _size: int, /) -> bytes:
    return array("h", (round(sample) for sample in array("f", summed))).tobytes()


@dataclass(frozen=True, slots=True)
class TwoPrograms:
    levels: Mapping[Entry, int]

    async def heard(self, entry: Entry, /) -> AsyncGenerator[bytes]:
        yield array("h", [self.levels[entry]] * LONG).tobytes()


async def mixed(levels: Mapping[Entry, int], *, paused: bool) -> int:
    player = Player(
        master=at_16_bits, clock=lambda: 0.0, mix=empty_mix(channels=channels(TREATMENTS), ducking=RULES, held=None)
    )
    sound = TwoPrograms(levels)
    for entry in levels:
        await relay_tools(EntrySound(sound=sound, entry=entry), player.output(KINDS[entry]))
    player.pause_listening(paused=paused)
    frames = [player(FRAME, 0.0) for _ in range(FRAMES)]
    return array("h", frames[-1])[-1]


async def test_a_ringing_on_the_alarm_channel_passes_over_a_song_on_the_programs_channel() -> None:
    assert await mixed({Entry.PROGRAMS: SONG, Entry.ALARM: RING}, paused=False) == RING + round(SONG * 0.3)


async def test_a_ringing_on_the_alarm_channel_passes_through_a_pause_of_listening() -> None:
    assert await mixed({Entry.PROGRAMS: SONG, Entry.ALARM: RING}, paused=True) == RING


async def test_a_notification_on_its_channel_ducks_a_song_on_the_programs_channel() -> None:
    assert await mixed({Entry.PROGRAMS: SONG, Entry.NOTIFICATION: BEEP}, paused=False) == BEEP + round(SONG * 0.3)


async def test_a_song_alone_on_the_programs_channel_plays_at_its_full_level() -> None:
    assert await mixed({Entry.PROGRAMS: SONG}, paused=False) == SONG
