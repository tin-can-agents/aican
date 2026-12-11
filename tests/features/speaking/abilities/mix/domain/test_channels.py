from aican.features.speaking.abilities.mix.domain.channels import (
    RANKS,
    UNTREATED,
    Channel,
    Flow,
    Kind,
    Pausing,
    Treatment,
    channels,
)
from aican.features.speaking.abilities.mix.domain.levels import FIXED

MUTED = Treatment(gain=0.0, pausing=Pausing.WAITS, trim=FIXED)


def priorities() -> list[Kind]:
    return sorted(RANKS, key=lambda kind: RANKS[kind].priority, reverse=True)


def test_the_channels_rank_from_the_voice_down_to_the_hold_music() -> None:
    assert priorities() == [
        Kind.VOICE,
        Kind.SIGNAL,
        Kind.ALARM,
        Kind.NOTIFICATION,
        Kind.CLIP,
        Kind.PROGRAMS,
        Kind.HOLD_MUSIC,
    ]


def test_every_kind_has_a_rank() -> None:
    assert set(RANKS) == set(Kind)


def test_the_voice_and_the_clip_play_in_turn() -> None:
    assert {kind for kind, rank in RANKS.items() if rank.flow is Flow.IN_TURN} == {Kind.VOICE, Kind.CLIP}


def test_a_signal_is_neither_above_nor_below_the_voice() -> None:
    assert RANKS[Kind.SIGNAL].priority == RANKS[Kind.VOICE].priority


def test_the_channels_an_outside_program_reaches_are_live() -> None:
    assert {kind for kind, rank in RANKS.items() if rank.flow is Flow.LIVE} == {
        Kind.ALARM,
        Kind.NOTIFICATION,
        Kind.PROGRAMS,
    }


def test_a_channel_takes_its_rank_and_its_treatment() -> None:
    assert channels({**UNTREATED, Kind.ALARM: MUTED})[Kind.ALARM] == Channel(
        priority=5, flow=Flow.LIVE, gain=0.0, pausing=Pausing.WAITS, trim=FIXED
    )


def test_untreated_channels_play_at_unity_through_a_pause() -> None:
    assert set(UNTREATED.values()) == {Treatment(gain=1.0, pausing=Pausing.PASSES, trim=FIXED)}


def test_every_kind_has_a_channel() -> None:
    assert set(channels(UNTREATED)) == set(Kind)
