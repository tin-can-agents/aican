from array import array
from dataclasses import dataclass, field

import pytest

from aican.features.speaking.abilities.mix.domain.channels import UNTREATED, Kind, Pausing, Treatment, channels
from aican.features.speaking.abilities.mix.domain.ducking import DuckingRules
from aican.features.speaking.abilities.mix.domain.levels import FIXED, Direction, Trim
from aican.features.speaking.abilities.mix.domain.mixing import empty_mix
from aican.features.speaking.abilities.mix.domain.played import Pause, Played
from aican.features.speaking.abilities.mix.domain.ports import Hushes, Pauses, Reference
from aican.features.speaking.abilities.mix.implementation.player import Player

CHANNELS = channels(UNTREATED)

FRAME = len(array("h", (0, 0)).tobytes())
DUE = 9.25


def samples(*values: int) -> bytes:
    return array("h", values).tobytes()


def at_16_bits(summed: bytes, _size: int, /) -> bytes:
    return array("h", (round(sample) for sample in array("f", summed))).tobytes()


@dataclass
class RecordedReference:
    played: list[Played] = field(default_factory=list[Played])

    def __call__(self, played: Played, /) -> None:
        self.played.append(played)


def pulled(player: Player, count: int) -> list[bytes]:
    return [player(FRAME, DUE) for _ in range(count)]


def player_heard_by(reference: Reference) -> Player:
    return Player(master=at_16_bits, clock=lambda: 7.5, reference=reference)


def test_the_player_gives_the_transport_what_it_was_asked_to_play() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.VOICE, samples(1, 2))
    assert player(FRAME, DUE) == samples(1, 2)


def test_the_player_gives_nothing_while_it_has_no_whole_frame() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.VOICE, samples(1))
    assert player(FRAME, DUE) == b""


def test_the_player_mixes_the_layers() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.HOLD_MUSIC, samples(1, 2))
    player.play(Kind.VOICE, samples(3, 4))
    player.play(Kind.HOLD_MUSIC, samples(10, 20))
    assert pulled(player, 2) == [samples(4, 6), samples(10, 20)]


def ends_late(summed: bytes, _size: int, /) -> bytes:
    return b"the end" if not summed else b"the sound"


def test_the_player_gives_what_the_master_makes_of_the_sum() -> None:
    player = Player(master=ends_late, clock=lambda: 0.0)
    player.play(Kind.VOICE, samples(1, 2))
    assert player(FRAME, DUE) == b"the sound"


def test_the_player_gives_what_the_master_still_holds_once_the_sound_is_over() -> None:
    player = Player(master=ends_late, clock=lambda: 0.0)
    assert player(FRAME, DUE) == b"the end"


def test_the_reference_is_what_the_master_gives() -> None:
    reference = RecordedReference()
    player = Player(master=ends_late, clock=lambda: 0.0, reference=reference)
    player.play(Kind.VOICE, samples(1, 2))
    _ = player(FRAME, DUE)
    assert reference.played == [Played(pcm=b"the sound", at=DUE)]


def test_stopping_a_layer_drops_it() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.HOLD_MUSIC, samples(3, 4))
    player.stop(Kind.HOLD_MUSIC)
    assert player(FRAME, DUE) == b""


def test_each_frame_played_is_given_as_the_reference_with_the_time_it_is_due() -> None:
    reference = RecordedReference()
    player = player_heard_by(reference)
    player.play(Kind.VOICE, samples(1, 2))
    _ = player(FRAME, DUE)
    assert reference.played == [Played(pcm=samples(1, 2), at=DUE)]


def test_no_reference_is_given_when_nothing_is_played() -> None:
    reference = RecordedReference()
    _ = player_heard_by(reference)(FRAME, DUE)
    assert reference.played == []


def test_a_player_without_a_reference_plays_all_the_same() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.VOICE, samples(1, 2))
    assert player(FRAME, DUE) == samples(1, 2)


def test_a_channel_plays_on_its_layer() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.output(Kind.CLIP).play(samples(1, 2))
    player.output(Kind.VOICE).play(samples(3, 4))
    assert pulled(player, 2) == [samples(1, 2), samples(3, 4)]


def test_a_channel_stops_its_own_layer_only() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.VOICE, samples(1, 2))
    player.output(Kind.HOLD_MUSIC).stop()
    assert player(FRAME, DUE) == samples(1, 2)


def test_the_voice_s_channel_stops_the_clip_in_turn_too() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.CLIP, samples(1, 2))
    player.output(Kind.VOICE).stop()
    assert player(FRAME, DUE) == b""


def test_the_first_audio_played_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    Player(master=at_16_bits, clock=lambda: 0.0).play(Kind.VOICE, samples(1))
    assert "playback starts" in caplog.text


def test_audio_added_while_some_is_queued_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.VOICE, samples(1))
    caplog.clear()
    player.play(Kind.VOICE, samples(2))
    assert caplog.text == ""


def test_stopping_keeps_the_sound_of_the_tools() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.PROGRAMS, samples(1, 2))
    player.output(Kind.VOICE).stop()
    assert player(FRAME, DUE) == samples(1, 2)


def test_the_speaker_s_voice_lowers_the_tools() -> None:
    player = Player(
        master=at_16_bits,
        clock=lambda: 0.0,
        mix=empty_mix(
            channels=CHANNELS, ducking=DuckingRules(lowered=0.5, drop=2, fade=100, quiet=0, rise=2), held=None
        ),
    )
    player.play(Kind.PROGRAMS, samples(100, 100))
    player.hear(talking=True)
    assert player(FRAME, DUE) == samples(100, 75)


def test_the_sound_of_the_tools_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    Player(master=at_16_bits, clock=lambda: 0.0).play(Kind.PROGRAMS, samples(1))
    assert caplog.text == ""


def test_the_hold_music_is_not_logged_as_playback(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    Player(master=at_16_bits, clock=lambda: 0.0).play(Kind.HOLD_MUSIC, samples(1))
    assert caplog.text == ""


def test_the_voice_over_the_tools_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.PROGRAMS, samples(1))
    player.play(Kind.VOICE, samples(2))
    assert "playback starts" in caplog.text


def test_a_retuned_player_mixes_by_the_new_rules() -> None:
    rules = DuckingRules(lowered=0.2, drop=4, fade=50, quiet=10, rise=8)
    started = DuckingRules(lowered=0.5, drop=2, fade=100, quiet=0, rise=2)
    player = Player(master=at_16_bits, clock=lambda: 0.0, mix=empty_mix(channels=CHANNELS, ducking=started, held=None))
    player.retune(channels=CHANNELS, ducking=rules, held=FRAME)
    assert player.mix == empty_mix(channels=CHANNELS, ducking=rules, held=FRAME)


def test_a_channel_tells_what_its_layer_still_has_to_play() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.HOLD_MUSIC, samples(1, 2, 3))
    _ = player(FRAME, DUE)
    assert player.output(Kind.HOLD_MUSIC).queued() == len(samples(3))


def test_a_channel_of_a_layer_never_played_has_nothing_to_play() -> None:
    assert Player(master=at_16_bits, clock=lambda: 0.0).output(Kind.CLIP).queued() == 0


@dataclass
class RecordedPauses:
    told: list[Pause] = field(default_factory=list[Pause])

    def __call__(self, pause: Pause, /) -> None:
        self.told.append(pause)


PAUSING = DuckingRules(lowered=0.5, drop=1, fade=100, quiet=0, rise=1)


def clip_player(pauses: Pauses) -> Player:
    player = Player(
        master=at_16_bits,
        clock=lambda: 7.5,
        pauses=pauses,
        mix=empty_mix(channels=CHANNELS, ducking=PAUSING, held=None),
    )
    player.play(Kind.CLIP, samples(*([100] * 20)))
    return player


def test_the_player_tells_when_what_plays_in_turn_pauses() -> None:
    pauses = RecordedPauses()
    player = clip_player(pauses)
    player.hear(talking=True)
    _ = pulled(player, 3)
    assert pauses.told == [Pause(paused=True, at=7.5)]


def test_the_player_tells_when_what_plays_in_turn_resumes() -> None:
    pauses = RecordedPauses()
    player = clip_player(pauses)
    player.hear(talking=True)
    _ = pulled(player, 2)
    player.hear(talking=False)
    _ = pulled(player, 2)
    assert pauses.told == [Pause(paused=True, at=7.5), Pause(paused=False, at=7.5)]


def test_the_player_tells_nothing_while_what_plays_in_turn_goes_on() -> None:
    pauses = RecordedPauses()
    _ = pulled(clip_player(pauses), 3)
    assert pauses.told == []


def test_the_player_tells_a_paused_turn_stopped_as_resumed() -> None:
    pauses = RecordedPauses()
    player = clip_player(pauses)
    player.hear(talking=True)
    _ = pulled(player, 2)
    player.output(Kind.VOICE).stop()
    _ = pulled(player, 1)
    assert pauses.told == [Pause(paused=True, at=7.5), Pause(paused=False, at=7.5)]


def test_a_player_told_of_no_pause_still_plays() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0, mix=empty_mix(channels=CHANNELS, ducking=PAUSING, held=None))
    player.play(Kind.CLIP, samples(*([100] * 20)))
    player.hear(talking=True)
    assert pulled(player, 3)[2] == b""


def test_a_pause_of_what_plays_in_turn_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    player = clip_player(RecordedPauses())
    player.hear(talking=True)
    _ = pulled(player, 2)
    assert "playback paused" in caplog.text


def test_a_resumption_of_what_plays_in_turn_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    player = clip_player(RecordedPauses())
    player.hear(talking=True)
    _ = pulled(player, 2)
    player.hear(talking=False)
    _ = pulled(player, 1)
    assert "playback resumed" in caplog.text


def waiting_player() -> Player:
    treatments = {**UNTREATED, Kind.VOICE: Treatment(gain=1.0, pausing=Pausing.WAITS, trim=FIXED)}
    player = Player(
        master=at_16_bits, clock=lambda: 0.0, mix=empty_mix(channels=channels(treatments), ducking=None, held=None)
    )
    player.play(Kind.VOICE, samples(1, 2))
    return player


def test_a_channel_that_waits_is_not_played_while_listening_is_paused() -> None:
    player = waiting_player()
    player.pause_listening(paused=True)
    assert player(FRAME, DUE) == b""


def test_a_channel_that_waited_plays_once_listening_resumes() -> None:
    player = waiting_player()
    player.pause_listening(paused=True)
    player.pause_listening(paused=False)
    assert player(FRAME, DUE) == samples(1, 2)


def test_a_pause_of_listening_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    waiting_player().pause_listening(paused=True)
    assert "listening paused" in caplog.text


def test_listening_resumed_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    waiting_player().pause_listening(paused=False)
    assert "listening resumed" in caplog.text


def test_a_retuned_player_plays_at_the_new_gains() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    louder = channels({**UNTREATED, Kind.VOICE: Treatment(gain=2.0, pausing=Pausing.PASSES, trim=FIXED)})
    player.retune(channels=louder, ducking=PAUSING, held=FRAME)
    player.play(Kind.VOICE, samples(1, 2))
    assert player(FRAME, DUE) == samples(2, 4)


def test_an_output_set_aside_lets_the_voice_play_first() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.CLIP, samples(1, 2))
    player.output(Kind.CLIP).set_aside(aside=True)
    player.play(Kind.VOICE, samples(3, 4))
    assert player(FRAME, DUE) == samples(3, 4)


def test_an_output_brought_back_plays_on() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.play(Kind.CLIP, samples(1, 2))
    player.output(Kind.CLIP).set_aside(aside=True)
    player.output(Kind.CLIP).set_aside(aside=False)
    assert player(FRAME, DUE) == samples(1, 2)


def test_a_clip_set_aside_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    Player(master=at_16_bits, clock=lambda: 0.0).set_aside(Kind.CLIP, aside=True)
    assert "clip set aside" in caplog.text


def test_a_clip_brought_back_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    Player(master=at_16_bits, clock=lambda: 0.0).set_aside(Kind.CLIP, aside=False)
    assert "clip brought back" in caplog.text


@dataclass
class RecordedHushes:
    told: list[frozenset[Kind]] = field(default_factory=list[frozenset[Kind]])

    def __call__(self, hushed: frozenset[Kind], /) -> None:
        self.told.append(hushed)


SILENCING = DuckingRules(lowered=0.0, drop=1, fade=1, quiet=0, rise=1)
LIVE = frozenset({Kind.ALARM, Kind.NOTIFICATION, Kind.PROGRAMS})


def programs_player(hushes: Hushes) -> Player:
    player = Player(
        master=at_16_bits,
        clock=lambda: 0.0,
        hushes=hushes,
        mix=empty_mix(channels=CHANNELS, ducking=SILENCING, held=None),
    )
    player.play(Kind.PROGRAMS, samples(*([100] * 20)))
    return player


def test_the_player_tells_when_a_live_channel_is_hushed() -> None:
    hushes = RecordedHushes()
    player = programs_player(hushes)
    player.hear(talking=True)
    _ = pulled(player, 2)
    assert hushes.told == [LIVE]


def test_the_player_tells_when_a_hushed_channel_is_heard_again() -> None:
    hushes = RecordedHushes()
    player = programs_player(hushes)
    player.hear(talking=True)
    _ = pulled(player, 2)
    player.hear(talking=False)
    _ = pulled(player, 2)
    assert hushes.told == [LIVE, frozenset()]


def test_the_player_tells_no_hush_while_every_live_channel_is_heard() -> None:
    hushes = RecordedHushes()
    _ = pulled(programs_player(hushes), 3)
    assert hushes.told == []


def test_a_hushed_channel_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    player = programs_player(RecordedHushes())
    player.hear(talking=True)
    _ = pulled(player, 2)
    assert "hushed: alarm, notification, programs" in caplog.text


def test_a_player_told_of_no_hush_still_plays() -> None:
    player = Player(
        master=at_16_bits, clock=lambda: 0.0, mix=empty_mix(channels=CHANNELS, ducking=SILENCING, held=None)
    )
    player.play(Kind.PROGRAMS, samples(*([100] * 20)))
    player.hear(talking=True)
    assert len(pulled(player, 3)) == 3


def player_that_may_go_louder_by(step: float) -> Player:
    trimmed = Treatment(gain=1.0, pausing=Pausing.PASSES, trim=Trim(step=step, ceiling=step, floor=-step))
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.retune(channels=channels({**UNTREATED, Kind.VOICE: trimmed}), ducking=PAUSING, held=FRAME)
    return player


def test_a_player_made_louder_plays_its_voice_louder() -> None:
    player = player_that_may_go_louder_by(20.0)
    _ = player.trim(Kind.VOICE, Direction.LOUDER)
    player.play(Kind.VOICE, samples(1, 2))
    assert player(FRAME, DUE) == samples(10, 20)


def test_a_player_made_louder_says_that_it_moved() -> None:
    assert player_that_may_go_louder_by(20.0).trim(Kind.VOICE, Direction.LOUDER)


def test_a_player_at_its_ceiling_says_that_it_did_not_move() -> None:
    player = player_that_may_go_louder_by(20.0)
    _ = player.trim(Kind.VOICE, Direction.LOUDER)
    assert not player.trim(Kind.VOICE, Direction.LOUDER)


def test_a_player_made_louder_logs_the_new_gain(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = player_that_may_go_louder_by(20.0).trim(Kind.VOICE, Direction.LOUDER)
    assert "voice at 20.0 dB from its settings, gain 10.000" in caplog.text


def test_a_player_at_its_ceiling_logs_it(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    player = player_that_may_go_louder_by(20.0)
    _ = player.trim(Kind.VOICE, Direction.LOUDER)
    _ = player.trim(Kind.VOICE, Direction.LOUDER)
    assert "voice already at its ceiling, 20.0 dB from its settings" in caplog.text


def test_a_channel_stopped_plays_its_uninterruptible_sound_to_the_end() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.output(Kind.VOICE).play_uninterruptible(samples(1, 2))
    player.output(Kind.VOICE).play(samples(3, 4))
    player.output(Kind.VOICE).stop()
    assert player(FRAME, DUE) + player(FRAME, DUE) == samples(1, 2)


def test_a_channel_dropped_plays_not_even_its_uninterruptible_sound() -> None:
    player = Player(master=at_16_bits, clock=lambda: 0.0)
    player.output(Kind.VOICE).play_uninterruptible(samples(1, 2))
    player.output(Kind.VOICE).drop()
    assert player(FRAME, DUE) == b""


def test_an_uninterruptible_sound_played_first_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    Player(master=at_16_bits, clock=lambda: 0.0).output(Kind.VOICE).play_uninterruptible(samples(1))
    assert "playback starts" in caplog.text
