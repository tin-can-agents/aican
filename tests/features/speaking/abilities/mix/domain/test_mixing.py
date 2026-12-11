from array import array
from dataclasses import replace

from aican.features.speaking.abilities.mix.domain.channels import UNTREATED, Kind, Pausing, Treatment, channels
from aican.features.speaking.abilities.mix.domain.ducking import Ducking, DuckingRules
from aican.features.speaking.abilities.mix.domain.levels import FIXED
from aican.features.speaking.abilities.mix.domain.mixing import (
    Mix,
    drop,
    empty_mix,
    hear,
    left,
    pause_listening,
    pull,
    queue,
    queue_uninterruptible,
    queued,
    retuned,
    set_aside,
    stop,
)

CHANNELS = channels(UNTREATED)


def samples(*values: int) -> bytes:
    return array("h", values).tobytes()


def summed(*values: int) -> bytes:
    return array("f", values).tobytes()


def mix_of(*sounds: tuple[Kind, bytes]) -> Mix:
    mix = empty_mix(channels=CHANNELS, ducking=None, held=None)
    for layer, pcm in sounds:
        mix = queue(mix, layer, pcm)
    return mix


def frames_of(mix: Mix, size: int, count: int) -> list[bytes]:
    frames: list[bytes] = []
    for _ in range(count):
        frame, mix = pull(mix, size)
        frames.append(frame)
    return frames


def test_an_empty_mix_holds_nothing() -> None:
    assert queued(empty_mix(channels=CHANNELS, ducking=None, held=None)) == 0


def test_a_sound_queued_is_held_whole() -> None:
    assert queued(mix_of((Kind.VOICE, samples(1, 2, 3)))) == len(samples(1, 2, 3))


def test_a_sound_is_pulled_frame_by_frame() -> None:
    assert frames_of(mix_of((Kind.VOICE, samples(1, 2, 3, 4))), len(samples(1, 2)), 2) == [
        summed(1, 2),
        summed(3, 4),
    ]


def test_nothing_is_pulled_until_a_whole_frame_is_queued() -> None:
    assert pull(mix_of((Kind.VOICE, samples(1))), len(samples(1, 2)))[0] == b""


def test_a_frame_not_pulled_stays_queued() -> None:
    mix = mix_of((Kind.VOICE, samples(1)))
    assert pull(mix, len(samples(1, 2)))[1] == mix


def test_a_sound_added_to_its_layer_follows_it() -> None:
    mix = mix_of((Kind.VOICE, samples(1)), (Kind.VOICE, samples(2)))
    assert pull(mix, len(samples(1, 2)))[0] == summed(1, 2)


def test_a_sound_in_turn_waits_for_the_sounds_in_turn_already_queued() -> None:
    mix = mix_of((Kind.CLIP, samples(1, 2)), (Kind.VOICE, samples(3, 4)))
    assert frames_of(mix, len(samples(1, 2)), 2) == [summed(1, 2), summed(3, 4)]


def test_a_clip_waits_for_the_voice_already_queued() -> None:
    mix = mix_of((Kind.VOICE, samples(1, 2)), (Kind.CLIP, samples(3, 4)))
    assert frames_of(mix, len(samples(1, 2)), 2) == [summed(1, 2), summed(3, 4)]


def test_a_layer_drained_starts_again_after_the_others_in_turn() -> None:
    mix = mix_of((Kind.VOICE, samples(1)), (Kind.CLIP, samples(2, 3)))
    _, played = pull(mix, len(samples(1)))
    again = queue(played, Kind.VOICE, samples(4))
    assert frames_of(again, len(samples(1)), 3) == [summed(2), summed(3), summed(4)]


def test_the_hold_music_plays_at_once_rather_than_after_the_voice_queued() -> None:
    mix = mix_of((Kind.VOICE, samples(1, 2, 3)), (Kind.HOLD_MUSIC, samples(10, 20)))
    assert frames_of(mix, len(samples(1)), 3) == [summed(11), summed(22), summed(3)]


def test_the_voice_plays_at_once_rather_than_after_the_hold_music_queued() -> None:
    mix = mix_of((Kind.HOLD_MUSIC, samples(10, 20)), (Kind.VOICE, samples(1, 2)))
    assert pull(mix, len(samples(1, 2)))[0] == summed(11, 22)


def test_a_sum_louder_than_full_scale_is_left_to_the_master() -> None:
    mix = mix_of((Kind.HOLD_MUSIC, samples(32000)), (Kind.VOICE, samples(1000)))
    assert pull(mix, len(samples(1)))[0] == summed(33000)


def test_a_sum_quieter_than_full_scale_is_left_to_the_master() -> None:
    mix = mix_of((Kind.HOLD_MUSIC, samples(-32000)), (Kind.VOICE, samples(-1000)))
    assert pull(mix, len(samples(1)))[0] == summed(-33000)


def test_a_layer_queued_after_a_frame_starts_at_the_end_of_what_is_left() -> None:
    mix = mix_of((Kind.CLIP, samples(1, 2, 3)))
    _, played = pull(mix, len(samples(1)))
    assert queued(queue(played, Kind.VOICE, samples(9))) == len(samples(2, 3, 9))


def test_a_sound_added_to_a_layer_partly_played_follows_what_is_left_of_it() -> None:
    _, played = pull(mix_of((Kind.VOICE, samples(1, 2))), len(samples(1)))
    assert frames_of(queue(played, Kind.VOICE, samples(3)), len(samples(1)), 2) == [summed(2), summed(3)]


def test_a_sound_ending_inside_a_frame_is_followed_by_the_next_within_it() -> None:
    mix = mix_of((Kind.VOICE, samples(1)), (Kind.CLIP, samples(10, 20)))
    assert pull(mix, len(samples(1, 2)))[0] == summed(1, 10)


RULES = DuckingRules(lowered=0.5, drop=2, fade=100, quiet=0, rise=2)


def ducked_mix(*sounds: tuple[Kind, bytes]) -> Mix:
    mix = empty_mix(channels=CHANNELS, ducking=RULES, held=None)
    for layer, pcm in sounds:
        mix = queue(mix, layer, pcm)
    return mix


def test_the_tools_play_at_once_rather_than_after_the_voice_queued() -> None:
    mix = mix_of((Kind.VOICE, samples(1, 2)), (Kind.PROGRAMS, samples(10, 20)))
    assert pull(mix, len(samples(1, 2)))[0] == summed(11, 22)


def test_the_voice_plays_at_once_rather_than_after_the_tools_queued() -> None:
    mix = mix_of((Kind.PROGRAMS, samples(10, 20)), (Kind.VOICE, samples(1, 2)))
    assert pull(mix, len(samples(1, 2)))[0] == summed(11, 22)


def test_the_tools_hold_only_their_latest_sound() -> None:
    mix = queue(
        queue(empty_mix(channels=CHANNELS, ducking=None, held=len(samples(1, 2))), Kind.PROGRAMS, samples(1, 2)),
        Kind.PROGRAMS,
        samples(3),
    )
    assert pull(mix, len(samples(1, 2)))[0] == summed(2, 3)


def test_the_tools_keep_whole_samples_when_their_oldest_sound_is_dropped() -> None:
    mix = queue(empty_mix(channels=CHANNELS, ducking=None, held=3), Kind.PROGRAMS, samples(1, 2, 3))
    assert pull(mix, len(samples(1)))[0] == summed(3)


def test_the_tools_wait_for_a_whole_frame_rather_than_play_a_part_of_one() -> None:
    mix = mix_of((Kind.VOICE, samples(1, 2)), (Kind.PROGRAMS, samples(10)))
    assert pull(mix, len(samples(1, 2)))[0] == summed(1, 2)


def test_the_tools_keep_a_part_of_a_frame_for_the_next_one() -> None:
    mix = mix_of((Kind.VOICE, samples(1, 2)), (Kind.PROGRAMS, samples(10)))
    _, played = pull(mix, len(samples(1, 2)))
    assert pull(queue(played, Kind.PROGRAMS, samples(20)), len(samples(1, 2)))[0] == summed(10, 20)


def test_stopping_the_voice_drops_the_whole_turn() -> None:
    stopped = stop(mix_of((Kind.VOICE, samples(1)), (Kind.CLIP, samples(2))), Kind.VOICE)
    assert queued(stopped) == 0


def test_stopping_the_voice_keeps_the_hold_music() -> None:
    stopped = stop(mix_of((Kind.VOICE, samples(1)), (Kind.HOLD_MUSIC, samples(2))), Kind.VOICE)
    assert pull(stopped, len(samples(1)))[0] == summed(2)


def test_stopping_the_voice_keeps_the_sound_of_the_tools() -> None:
    stopped = stop(mix_of((Kind.VOICE, samples(1)), (Kind.PROGRAMS, samples(2))), Kind.VOICE)
    assert pull(stopped, len(samples(1)))[0] == summed(2)


def test_stopping_the_hold_music_keeps_the_voice() -> None:
    stopped = stop(mix_of((Kind.VOICE, samples(1)), (Kind.HOLD_MUSIC, samples(2))), Kind.HOLD_MUSIC)
    assert pull(stopped, len(samples(1)))[0] == summed(1)


def test_the_tools_play_unchanged_while_nobody_speaks() -> None:
    mix = ducked_mix((Kind.PROGRAMS, samples(100, 100)))
    assert pull(mix, len(samples(1, 2)))[0] == summed(100, 100)


def test_the_bridge_s_voice_ramps_the_tools_down() -> None:
    mix = ducked_mix((Kind.VOICE, samples(0, 0)), (Kind.PROGRAMS, samples(100, 100)))
    assert pull(mix, len(samples(1, 2)))[0] == summed(100, 75)


def test_the_tools_below_silence_ramp_down_towards_it() -> None:
    mix = ducked_mix((Kind.VOICE, samples(0, 0)), (Kind.PROGRAMS, samples(-100, -100)))
    assert pull(mix, len(samples(1, 2)))[0] == summed(-100, -75)


def test_the_speaker_s_voice_ramps_the_tools_down() -> None:
    mix = hear(ducked_mix((Kind.PROGRAMS, samples(100, 100))), talking=True)
    assert pull(mix, len(samples(1, 2)))[0] == summed(100, 75)


def test_the_tools_go_on_from_the_level_they_reached() -> None:
    mix = ducked_mix((Kind.VOICE, samples(0, 0, 0, 0)), (Kind.PROGRAMS, samples(100, 100, 100, 100)))
    assert frames_of(mix, len(samples(1, 2)), 2)[1] == summed(50, 50)


def test_the_tools_come_back_up_once_everyone_is_quiet() -> None:
    mix = ducked_mix((Kind.VOICE, samples(0, 0)), (Kind.PROGRAMS, samples(100, 100, 100, 100)))
    assert frames_of(mix, len(samples(1, 2)), 2)[1] == summed(50, 75)


def test_a_voice_queued_but_not_yet_heard_leaves_the_clip_before_it_unchanged() -> None:
    mix = ducked_mix((Kind.CLIP, samples(100, 100)), (Kind.VOICE, samples(0, 0)))
    assert pull(mix, len(samples(1, 2)))[0] == summed(100, 100)


def test_the_level_moves_on_while_nothing_plays() -> None:
    mix = hear(ducked_mix(), talking=True)
    _, later = pull(mix, len(samples(1, 2)))
    assert pull(queue(hear(later, talking=False), Kind.PROGRAMS, samples(100, 100)), len(samples(1, 2)))[0] == summed(
        50, 75
    )


def test_the_level_moves_by_the_whole_samples_of_a_frame_only() -> None:
    mix = hear(ducked_mix(), talking=True)
    assert pull(mix, len(samples(1)) + 1)[1].levels[Kind.PROGRAMS] == Ducking(
        rules=RULES, level=0.75, speaker=True, quiet_for=0
    )


def test_the_level_is_kept_when_the_voice_is_stopped() -> None:
    mix = ducked_mix((Kind.VOICE, samples(0, 0, 0, 0)), (Kind.PROGRAMS, samples(100, 100, 100, 100)))
    _, played = pull(mix, len(samples(1, 2)))
    assert pull(hear(stop(played, Kind.VOICE), talking=True), len(samples(1, 2)))[0] == summed(50, 50)


def test_hearing_the_speaker_leaves_a_mix_without_ducking_unchanged() -> None:
    mix = mix_of((Kind.PROGRAMS, samples(1)))
    assert hear(mix, talking=True) == mix


GENTLER = DuckingRules(lowered=0.2, drop=4, fade=50, quiet=10, rise=8)


def heard_mix() -> Mix:
    return hear(ducked_mix((Kind.PROGRAMS, samples(10, 20, 30, 40))), talking=True)


def ducking_of(mix: Mix) -> Ducking:
    return mix.levels[Kind.PROGRAMS]


def test_a_retuned_mix_ducks_by_the_new_rules() -> None:
    assert ducking_of(retuned(heard_mix(), channels=CHANNELS, ducking=GENTLER, held=8)).rules == GENTLER


def test_a_retuned_mix_keeps_the_level_its_sound_has_reached() -> None:
    mix = pull(heard_mix(), len(samples(1, 2)))[1]
    assert ducking_of(retuned(mix, channels=CHANNELS, ducking=GENTLER, held=8)).level == ducking_of(mix).level


def test_a_retuned_mix_holds_the_new_amount_of_the_tools_sound() -> None:
    assert retuned(heard_mix(), channels=CHANNELS, ducking=GENTLER, held=8).held == 8


def test_a_retuned_mix_keeps_its_sounds() -> None:
    mix = heard_mix()
    assert retuned(mix, channels=CHANNELS, ducking=GENTLER, held=8).sounds == mix.sounds


def test_a_clip_retuned_still_drops_to_nothing() -> None:
    assert retuned(heard_mix(), channels=CHANNELS, ducking=GENTLER, held=8).levels[Kind.CLIP].rules.lowered == 0.0


def test_a_mix_without_ducking_stays_without_when_retuned() -> None:
    assert retuned(mix_of((Kind.VOICE, samples(1))), channels=CHANNELS, ducking=GENTLER, held=8).levels == {}


def test_every_layer_below_the_voice_has_a_level() -> None:
    assert set(ducked_mix().levels) == {Kind.ALARM, Kind.NOTIFICATION, Kind.CLIP, Kind.PROGRAMS, Kind.HOLD_MUSIC}


def test_the_hold_music_goes_down_under_the_tools() -> None:
    mix = ducked_mix((Kind.PROGRAMS, samples(0, 0)), (Kind.HOLD_MUSIC, samples(100, 100)))
    assert pull(mix, len(samples(1, 2)))[0] == summed(100, 75)


def test_the_tools_stay_up_over_the_hold_music() -> None:
    mix = ducked_mix((Kind.HOLD_MUSIC, samples(0, 0)), (Kind.PROGRAMS, samples(100, 100)))
    assert pull(mix, len(samples(1, 2)))[0] == summed(100, 100)


def silenced_mix(*sounds: tuple[Kind, bytes]) -> Mix:
    mix = hear(ducked_mix(*sounds), talking=True)
    return frames_of_mix(mix, len(samples(1, 2)), 52)


def frames_of_mix(mix: Mix, size: int, count: int) -> Mix:
    for _ in range(count):
        _, mix = pull(mix, size)
    return mix


def test_a_clip_at_nothing_gives_no_frame() -> None:
    mix = silenced_mix((Kind.CLIP, samples(*([100] * 200))))
    assert pull(mix, len(samples(1, 2)))[0] == b""


def test_a_clip_at_nothing_keeps_its_place() -> None:
    mix = silenced_mix((Kind.CLIP, samples(*([100] * 200))))
    assert pull(mix, len(samples(1, 2)))[1].sounds == mix.sounds


def test_the_tools_at_nothing_go_on_unheard() -> None:
    mix = silenced_mix((Kind.PROGRAMS, samples(*([100] * 200))))
    assert pull(mix, len(samples(1, 2)))[0] == summed(0, 0)


def test_a_voice_after_a_clip_at_nothing_waits_with_it() -> None:
    mix = silenced_mix((Kind.CLIP, samples(*([100] * 200))), (Kind.VOICE, samples(7, 7)))
    assert pull(mix, len(samples(1, 2)))[1].sounds[Kind.VOICE] == mix.sounds[Kind.VOICE]


def test_the_hold_music_at_nothing_leaves_the_voice_playing() -> None:
    mix = silenced_mix((Kind.HOLD_MUSIC, samples(*([100] * 200))), (Kind.VOICE, samples(*([7] * 200))))
    assert pull(mix, len(samples(1, 2)))[0] == summed(7, 7)


def treated(kind: Kind, treatment: Treatment) -> Mix:
    return empty_mix(channels=channels({**UNTREATED, kind: treatment}), ducking=None, held=None)


def test_a_channel_plays_at_its_gain() -> None:
    mix = queue(
        treated(Kind.VOICE, Treatment(gain=0.5, pausing=Pausing.PASSES, trim=FIXED)), Kind.VOICE, samples(100, 100)
    )
    assert pull(mix, len(samples(1, 2)))[0] == summed(50, 50)


def test_the_gain_of_one_channel_leaves_the_others_unchanged() -> None:
    mix = treated(Kind.HOLD_MUSIC, Treatment(gain=0.5, pausing=Pausing.PASSES, trim=FIXED))
    mixed = queue(queue(mix, Kind.HOLD_MUSIC, samples(100)), Kind.VOICE, samples(10))
    assert pull(mixed, len(samples(1)))[0] == summed(60)


def test_a_channel_louder_than_full_scale_by_its_gain_is_left_to_the_master() -> None:
    mix = queue(
        treated(Kind.PROGRAMS, Treatment(gain=4.0, pausing=Pausing.PASSES, trim=FIXED)), Kind.PROGRAMS, samples(20000)
    )
    assert pull(mix, len(samples(1)))[0] == summed(80000)


def test_a_channel_quieter_than_full_scale_by_its_gain_is_left_to_the_master() -> None:
    mix = queue(
        treated(Kind.PROGRAMS, Treatment(gain=4.0, pausing=Pausing.PASSES, trim=FIXED)), Kind.PROGRAMS, samples(-20000)
    )
    assert pull(mix, len(samples(1)))[0] == summed(-80000)


def test_a_channel_above_full_scale_still_mixes_with_the_others() -> None:
    mix = queue(
        treated(Kind.PROGRAMS, Treatment(gain=4.0, pausing=Pausing.PASSES, trim=FIXED)), Kind.PROGRAMS, samples(10000)
    )
    assert pull(queue(mix, Kind.VOICE, samples(-20000)), len(samples(1)))[0] == summed(20000)


def paused_mix(pausing: Pausing, kind: Kind) -> Mix:
    mix = treated(kind, Treatment(gain=1.0, pausing=pausing, trim=FIXED))
    return pause_listening(queue(mix, kind, samples(100, 100)), paused=True)


def test_a_channel_that_goes_on_unheard_gives_no_sound_during_a_pause() -> None:
    assert pull(paused_mix(Pausing.GOES_ON_UNHEARD, Kind.PROGRAMS), len(samples(1)))[0] == b""


def test_a_channel_that_goes_on_unheard_moves_on_during_a_pause() -> None:
    assert pull(paused_mix(Pausing.GOES_ON_UNHEARD, Kind.PROGRAMS), len(samples(1)))[1].sounds[
        Kind.PROGRAMS
    ].position == len(samples(1))


def test_a_channel_that_waits_gives_no_sound_during_a_pause() -> None:
    assert pull(paused_mix(Pausing.WAITS, Kind.HOLD_MUSIC), len(samples(1)))[0] == b""


def test_a_channel_that_passes_is_heard_during_a_pause() -> None:
    assert pull(paused_mix(Pausing.PASSES, Kind.ALARM), len(samples(1)))[0] == summed(100)


def test_a_channel_declared_waiting_plays_while_listening_is_not_paused() -> None:
    mix = queue(treated(Kind.VOICE, Treatment(gain=1.0, pausing=Pausing.WAITS, trim=FIXED)), Kind.VOICE, samples(100))
    assert pull(mix, len(samples(1)))[0] == summed(100)


def test_listening_resumed_is_no_longer_paused() -> None:
    assert not pause_listening(paused_mix(Pausing.WAITS, Kind.VOICE), paused=False).listening_paused


def test_a_new_mix_listens() -> None:
    assert not empty_mix(channels=CHANNELS, ducking=None, held=None).listening_paused


def test_a_retuned_mix_takes_the_new_channels() -> None:
    louder = channels({**UNTREATED, Kind.CLIP: Treatment(gain=2.0, pausing=Pausing.WAITS, trim=FIXED)})
    assert retuned(heard_mix(), channels=louder, ducking=GENTLER, held=8).channels == louder


def test_a_retuned_mix_keeps_the_pause_of_listening() -> None:
    mix = replace(heard_mix(), listening_paused=True)
    assert retuned(mix, channels=CHANNELS, ducking=GENTLER, held=8).listening_paused


def test_a_mix_starts_with_nothing_set_aside() -> None:
    assert empty_mix(channels=CHANNELS, ducking=None, held=None).aside == frozenset()


def test_a_clip_brought_back_is_no_longer_set_aside() -> None:
    mix = set_aside(set_aside(mix_of((Kind.CLIP, samples(1))), Kind.CLIP, aside=True), Kind.CLIP, aside=False)
    assert mix.aside == frozenset()


def test_stopping_a_clip_set_aside_brings_nothing_back() -> None:
    mix = set_aside(mix_of((Kind.CLIP, samples(1))), Kind.CLIP, aside=True)
    assert stop(mix, Kind.CLIP).aside == frozenset()


def test_stopping_a_clip_set_aside_drops_it() -> None:
    mix = set_aside(mix_of((Kind.CLIP, samples(1))), Kind.CLIP, aside=True)
    assert queued(stop(mix, Kind.CLIP)) == 0


def test_a_voice_queued_while_a_clip_is_set_aside_starts_at_once() -> None:
    mix = set_aside(mix_of((Kind.CLIP, samples(1, 2, 3))), Kind.CLIP, aside=True)
    assert queue(mix, Kind.VOICE, samples(9)).sounds[Kind.VOICE].start == 0


def test_a_voice_queued_after_a_clip_plays_once_the_clip_is_stopped() -> None:
    mix = mix_of((Kind.CLIP, samples(1, 2)), (Kind.VOICE, samples(9)))
    assert pull(stop(mix, Kind.CLIP), len(samples(1)))[0] == summed(9)


def test_stopping_the_voice_keeps_the_hold_music_waiting_in_no_turn() -> None:
    mix = mix_of((Kind.HOLD_MUSIC, samples(5)), (Kind.VOICE, samples(1)))
    assert stop(mix, Kind.VOICE).sounds[Kind.HOLD_MUSIC].start == 0


def test_a_clip_set_aside_behind_the_voice_comes_back_at_once_once_the_voice_is_stopped() -> None:
    mix = set_aside(mix_of((Kind.VOICE, samples(1, 2)), (Kind.CLIP, samples(7))), Kind.CLIP, aside=True)
    stopped = stop(queue(mix, Kind.NOTIFICATION, samples(5)), Kind.VOICE)
    assert pull(set_aside(stopped, Kind.CLIP, aside=False), len(samples(1)))[0] == summed(12)


def test_stopping_the_voice_keeps_a_sound_in_turn_of_the_same_priority() -> None:
    equal = {**CHANNELS, Kind.CLIP: replace(CHANNELS[Kind.CLIP], priority=CHANNELS[Kind.VOICE].priority)}
    mix = queue(
        queue(empty_mix(channels=equal, ducking=None, held=None), Kind.VOICE, samples(1)), Kind.CLIP, samples(2)
    )
    assert queued(stop(mix, Kind.VOICE)) == len(samples(2))


def test_a_voice_due_after_the_frame_does_not_duck_it_yet() -> None:
    mix = ducked_mix((Kind.CLIP, samples(0, 0)), (Kind.VOICE, samples(0, 0)), (Kind.NOTIFICATION, samples(100, 100)))
    assert pull(mix, len(samples(1, 2)))[1].levels[Kind.NOTIFICATION].level == 1.0


def test_a_fresh_mix_is_unchanged_when_listening_goes_on() -> None:
    mix = empty_mix(channels=CHANNELS, ducking=None, held=None)
    assert pause_listening(mix, paused=False) == mix


def test_the_bridge_s_voice_ducks_a_clip_set_aside() -> None:
    mix = set_aside(ducked_mix((Kind.CLIP, samples(*([100] * 20)))), Kind.CLIP, aside=True)
    assert pull(queue(mix, Kind.VOICE, samples(0, 0)), len(samples(1, 2)))[1].levels[Kind.CLIP].level < 1.0


HELD = len(samples(1, 2))
SILENCED = DuckingRules(lowered=0.0, drop=1, fade=1, quiet=0, rise=1)


def captured_under_the_voice(kind: Kind, chunks: int) -> Mix:
    mix = queue(empty_mix(channels=CHANNELS, ducking=SILENCED, held=HELD), Kind.VOICE, samples(*([1] * chunks)))
    for _ in range(chunks):
        mix = queue(mix, kind, samples(7))
        _, mix = pull(mix, len(samples(1)))
    return mix


def test_an_alarm_held_at_nothing_under_the_voice_keeps_no_more_than_its_bound() -> None:
    assert left(captured_under_the_voice(Kind.ALARM, 20), Kind.ALARM) <= HELD


def test_a_notification_held_at_nothing_under_the_voice_keeps_no_more_than_its_bound() -> None:
    assert left(captured_under_the_voice(Kind.NOTIFICATION, 20), Kind.NOTIFICATION) <= HELD


def insisting(before: bytes, insisted: bytes, after: bytes) -> Mix:
    said = queue_uninterruptible(mix_of((Kind.VOICE, before)), Kind.VOICE, insisted)
    return queue(said, Kind.VOICE, after)


def drained(mix: Mix) -> bytes:
    return b"".join(frames_of(mix, len(samples(1)), 8))


def test_an_uninterruptible_sound_plays_in_its_turn() -> None:
    assert drained(insisting(samples(1), samples(2, 3), samples(4))) == summed(1, 2, 3, 4)


def test_stopping_before_an_uninterruptible_sound_leaves_it_alone() -> None:
    assert drained(stop(insisting(samples(1), samples(2, 3), samples(4)), Kind.VOICE)) == summed(2, 3)


def test_stopping_within_an_uninterruptible_sound_leaves_its_rest() -> None:
    _, played = pull(insisting(samples(1), samples(2, 3), samples(4)), len(samples(1, 2)))
    assert drained(stop(played, Kind.VOICE)) == summed(3)


def test_stopping_after_an_uninterruptible_sound_leaves_nothing() -> None:
    _, played = pull(insisting(samples(1), samples(2, 3), samples(4)), len(samples(1, 2, 3)))
    assert Kind.VOICE not in stop(played, Kind.VOICE).sounds


def test_a_sound_queued_within_an_uninterruptible_one_leaves_its_rest_uninterruptible() -> None:
    _, played = pull(insisting(samples(1), samples(2, 3), samples(4)), len(samples(1, 2)))
    assert drained(stop(queue(played, Kind.VOICE, samples(5)), Kind.VOICE)) == summed(3)


def test_uninterruptible_sounds_apart_both_outlast_a_stop() -> None:
    mix = queue_uninterruptible(insisting(samples(1), samples(2), samples(3)), Kind.VOICE, samples(4))
    assert drained(stop(mix, Kind.VOICE)) == summed(2, 4)


def test_an_uninterruptible_sound_outlasts_every_stop() -> None:
    mix = insisting(samples(1), samples(2, 3), samples(4))
    assert drained(stop(stop(mix, Kind.VOICE), Kind.VOICE)) == summed(2, 3)


def test_an_uninterruptible_sound_left_by_a_stop_waits_for_no_clip() -> None:
    mix = queue_uninterruptible(mix_of((Kind.CLIP, samples(1, 1))), Kind.VOICE, samples(2))
    assert drained(stop(mix, Kind.VOICE)) == summed(2)


def test_dropping_a_channel_leaves_not_even_an_uninterruptible_sound() -> None:
    assert queued(drop(insisting(samples(1), samples(2, 3), samples(4)), Kind.VOICE)) == 0


def test_a_sound_queued_once_an_uninterruptible_one_is_over_is_not_taken_for_it() -> None:
    _, played = pull(queue_uninterruptible(mix_of(), Kind.VOICE, samples(1)), len(samples(1)))
    assert queued(stop(queue(played, Kind.VOICE, samples(5)), Kind.VOICE)) == 0


def test_the_sound_of_a_program_is_never_uninterruptible() -> None:
    mix = queue_uninterruptible(mix_of(), Kind.PROGRAMS, samples(1))
    assert queue(mix, Kind.PROGRAMS, samples(2)).sounds[Kind.PROGRAMS].uninterruptible == ()
