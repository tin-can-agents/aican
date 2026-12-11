import logging
import time
import wave
from dataclasses import dataclass
from pathlib import Path

import pytest
from aican_audio_source import audio as contract
from aican_kernel.adapter import Context
from aican_kernel.bus import Bus

from aican.configuration.settings import HoldMusicSettings
from aican.entrypoints.speaking.hold_music import Read, music_opened
from aican.entrypoints.speaking.reading import Reader
from aican.features.speaking.abilities.hold_music.domain.reading import Mode, Reading
from aican.features.speaking.abilities.mix.domain.channels import Kind
from aican.features.speaking.abilities.mix.implementation.player import Outlet, Player
from aican.features.speaking.domain.audio import Audio, AudioRefused

pytestmark = pytest.mark.anyio


def context() -> Context:
    return Context(brick="hold_music", clock=time.monotonic, publish=Bus(buffer=1).publish)


def unchanged(summed: bytes, _size: int, /) -> bytes:
    return summed


class Unchanged:
    def push(self, pcm: bytes, /) -> bytes:
        return pcm

    def end(self) -> bytes:
        return b""


def music_channel() -> Outlet:
    return Player(master=unchanged, clock=lambda: 0.0).output(Kind.HOLD_MUSIC)


def settings_of(**values: object) -> HoldMusicSettings:
    return HoldMusicSettings.model_validate(values)


async def test_the_none_adapter_plays_no_music() -> None:
    async with music_opened(settings_of(adapter="none"), settings_of(), music_channel(), Unchanged, context()) as music:
        assert music is None


async def test_the_default_music_plays() -> None:
    async with music_opened(settings_of(), settings_of(), music_channel(), Unchanged, context()) as music:
        assert music is not None


async def test_the_music_has_the_fades_of_the_hold_music() -> None:
    hold = settings_of(fade_in=2.0, fade_out=0.7)
    async with music_opened(settings_of(), hold, music_channel(), Unchanged, context()) as music:
        assert music is not None
        assert (music.fade_in, music.fade_out) == (2.0, 0.7)


async def test_the_music_says_where_it_plays_from(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        async with music_opened(settings_of(), settings_of(), music_channel(), Unchanged, context()):
            pass
    assert "hold music ready: " in caplog.text


def a_track(location: str) -> contract.Track:
    address = contract.Address(location=location, shown="the song")
    return contract.Track(title="Song", artist="Singer", address=address, live=False, timeout=None)


@dataclass(frozen=True)
class Source:
    given: contract.Tracks | contract.AudioRefused

    def tracks(self) -> contract.Tracks | contract.AudioRefused:
        return self.given

    def find(self, _asked: str, /) -> contract.Tracks | contract.AudioRefused:
        return self.given


def read(given: contract.Tracks | contract.AudioRefused, *, repeat: bool = True) -> Read:
    reading = Reading(mode=Mode.IN_ORDER, repeat=repeat)
    return Read(Reader(source=Source(given), reading=reading), Unchanged)


def sound(path: Path) -> str:
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(48000)
        wav.writeframes(b"\x01\x00" * 4800)
    return str(path)


def test_a_refusal_of_the_source_is_a_refusal_of_the_music() -> None:
    assert read(contract.AudioRefused(reason="no song")).pick() == AudioRefused(reason="no song")


def test_the_track_picked_gives_its_name_and_its_sound(tmp_path: Path) -> None:
    picked = read((a_track(sound(tmp_path / "song.wav")),)).pick()
    assert isinstance(picked, Audio)
    assert (picked.name, b"".join(frame for frame in picked.frames if isinstance(frame, bytes))) == (
        "Singer - Song",
        b"\x01\x00" * 4800,
    )


def test_the_music_that_does_not_repeat_stops_after_its_last_track() -> None:
    once = read((a_track("/song.wav"),), repeat=False)
    assert [isinstance(once.pick(), Audio), once.pick()] == [True, AudioRefused(reason="every track has played")]
