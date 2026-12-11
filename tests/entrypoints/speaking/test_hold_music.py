import logging
import time

import pytest
from aican_audio_source import audio as contract
from aican_kernel.adapter import Context
from aican_kernel.bus import Bus

from aican.configuration.settings import HoldMusicSettings
from aican.entrypoints.speaking.hold_music import Translated, music_opened
from aican.features.speaking.abilities.hold_music.domain.audio import Audio, AudioRefused, AudioUnreadable
from aican.features.speaking.abilities.mix.domain.channels import Kind
from aican.features.speaking.abilities.mix.implementation.player import Outlet, Player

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


class Source:
    def __init__(self, picked: contract.Audio | contract.AudioRefused) -> None:
        self._picked: contract.Audio | contract.AudioRefused = picked

    def find(self, _asked: str, /) -> contract.Audio | contract.AudioRefused:
        return self._picked

    def pick(self) -> contract.Audio | contract.AudioRefused:
        return self._picked


def test_a_refusal_of_the_source_is_a_refusal_of_the_music() -> None:
    assert Translated(Source(contract.AudioRefused(reason="no song")), Unchanged).pick() == AudioRefused(
        reason="no song"
    )


def test_the_audio_picked_keeps_its_name_and_whether_it_is_live() -> None:
    picked = contract.Audio(name="radio", frames=iter(()), live=True)
    translated = Translated(Source(picked), Unchanged).pick()
    assert isinstance(translated, Audio)
    assert (translated.name, translated.live) == ("radio", True)


def test_the_frames_keep_their_sound_and_say_why_a_track_is_unreadable() -> None:
    picked = contract.Audio(name="song", frames=iter((b"\x01\x00", contract.AudioUnreadable(reason="cut"))), live=False)
    translated = Translated(Source(picked), Unchanged).pick()
    assert isinstance(translated, Audio)
    assert list(translated.frames) == [b"\x01\x00", AudioUnreadable(reason="cut")]
