from aican.configuration.settings import HoldMusicSettings, NoHoldMusicSettings
from aican.entrypoints.voice import chosen_hold_music
from aican.features.speaking.abilities.mix.domain.mixing import Layer
from aican.features.speaking.abilities.mix.implementation.player import Channel, Player

RATE = 48000


def music_channel() -> Channel:
    return Player(clock=lambda: 0.0).channel(Layer.MUSIC)


def test_no_hold_music_plays_with_the_none_adapter() -> None:
    assert chosen_hold_music(HoldMusicSettings(source=NoHoldMusicSettings()), RATE, music_channel()) is None


def test_the_default_hold_music_plays() -> None:
    assert chosen_hold_music(HoldMusicSettings(), RATE, music_channel()) is not None
