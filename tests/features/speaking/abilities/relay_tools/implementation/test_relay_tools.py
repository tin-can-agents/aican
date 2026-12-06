from collections.abc import AsyncGenerator
from dataclasses import dataclass, field

import pytest

from aican.features.speaking.abilities.relay_tools.domain.ports import Sound, Speaker
from aican.features.speaking.abilities.relay_tools.implementation.relay_tools import relay_tools


@dataclass(frozen=True)
class Heard:
    chunks: tuple[bytes, ...]

    async def heard(self) -> AsyncGenerator[bytes]:
        for chunk in self.chunks:
            yield chunk


@dataclass
class RecordedSpeaker:
    played: list[bytes] = field(default_factory=list[bytes])

    def play(self, pcm: bytes) -> None:
        self.played.append(pcm)


async def played_by(sound: Sound, speaker: Speaker) -> None:
    await relay_tools(sound, speaker)


async def relayed(*chunks: bytes) -> list[bytes]:
    speaker = RecordedSpeaker()
    await played_by(Heard(chunks=chunks), speaker)
    return speaker.played


@pytest.mark.anyio
async def test_the_sound_heard_is_played() -> None:
    assert await relayed(b"\x01\x00", b"\x02\x00") == [b"\x01\x00", b"\x02\x00"]


@pytest.mark.anyio
async def test_silence_heard_is_not_played() -> None:
    assert await relayed(b"\x00\x00", b"\x02\x00") == [b"\x02\x00"]


@pytest.mark.anyio
async def test_nothing_heard_plays_nothing() -> None:
    assert await relayed() == []
