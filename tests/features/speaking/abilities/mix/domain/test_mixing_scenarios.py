from array import array
from dataclasses import replace

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from aican.features.speaking.abilities.mix.domain.channels import UNTREATED, Kind, Pausing, channels
from aican.features.speaking.abilities.mix.domain.ducking import DuckingRules
from aican.features.speaking.abilities.mix.domain.levels import AtLimit, Bound, Direction, Trim
from aican.features.speaking.abilities.mix.domain.mixing import (
    SAMPLE,
    Mix,
    empty_mix,
    hear,
    hushed,
    pause_listening,
    pull,
    queue,
    retuned,
    set_aside,
    stop,
    trimmed,
    turn_paused,
)

CHANNELS = channels(UNTREATED)

scenarios("mixing.feature")

RATE = 100
RULES = DuckingRules(lowered=0.3, drop=20, fade=1000, quiet=200, rise=100)
LONG = 30.0
KINDS = {
    "voice": Kind.VOICE,
    "alarm": Kind.ALARM,
    "notification": Kind.NOTIFICATION,
    "clip": Kind.CLIP,
    "programs": Kind.PROGRAMS,
    "hold music": Kind.HOLD_MUSIC,
}
PAUSINGS = {
    "passes": Pausing.PASSES,
    "waits": Pausing.WAITS,
    "wait": Pausing.WAITS,
    "go on unheard": Pausing.GOES_ON_UNHEARD,
}


def samples(seconds: float) -> int:
    return round(seconds * RATE)


def sound(seconds: float) -> bytes:
    return array("h", [1000] * samples(seconds)).tobytes()


def passed(mix: Mix, seconds: float) -> Mix:
    for _ in range(samples(seconds)):
        _, mix = pull(mix, SAMPLE)
    return mix


def talking(mix: Mix, seconds: float) -> Mix:
    return passed(hear(mix, talking=True), seconds)


def quiet(mix: Mix, seconds: float) -> Mix:
    return passed(hear(mix, talking=False), seconds)


def played(mix: Mix, layer: Kind) -> float:
    return mix.sounds[layer].position / SAMPLE / RATE


def loudness(mix: Mix) -> float:
    frame, _ = pull(mix, SAMPLE)
    return sum(array("f", frame)) / 1000


def treated(mix: Mix, name: str, *, gain: float | None = None, pausing: Pausing | None = None) -> Mix:
    kind = KINDS[name]
    channel = mix.channels[kind]
    changed = replace(
        channel,
        gain=channel.gain if gain is None else gain,
        pausing=channel.pausing if pausing is None else pausing,
    )
    return replace(mix, channels={**mix.channels, kind: changed})


def stepped_again(mix: Mix, direction: Direction, times: int) -> Mix:
    for _ in range(times):
        moved = trimmed(mix, Kind.VOICE, direction)
        assert isinstance(moved, Mix)
        mix = moved
    return mix


def reloaded(mix: Mix, **changes: float) -> Mix:
    voice = mix.channels[Kind.VOICE]
    gain = changes.pop("gain", voice.gain)
    changed = replace(voice, gain=gain, trim=replace(voice.trim, **changes))
    return retuned(mix, channels={**mix.channels, Kind.VOICE: changed}, ducking=RULES, held=len(sound(LONG)))


def current(mix: Mix, outcome: Mix | AtLimit | None) -> Mix:
    return outcome if isinstance(outcome, Mix) else mix


def paused_for(mix: Mix, seconds: float) -> Mix:
    return passed(pause_listening(mix, paused=True), seconds)


def resumed_for(mix: Mix, seconds: float) -> Mix:
    return passed(pause_listening(mix, paused=False), seconds)


@pytest.fixture
def mix() -> Mix:
    return empty_mix(channels=CHANNELS, ducking=RULES, held=None)


@pytest.fixture
def outcome() -> Mix | AtLimit | None:
    return None


@given(
    parsers.parse("the voice may go {ceiling:g} dB louder and {floor:g} dB softer by steps of {step:g} dB"),
    target_fixture="mix",
)
def voice_trim(mix: Mix, ceiling: float, floor: float, step: float) -> Mix:
    voice = replace(mix.channels[Kind.VOICE], trim=Trim(step=step, ceiling=ceiling, floor=-floor))
    return replace(mix, channels={**mix.channels, Kind.VOICE: voice})


@given(parsers.parse("the voice was made louder {times:d} times"), target_fixture="mix")
def voice_was_louder(mix: Mix, times: int) -> Mix:
    return stepped_again(mix, Direction.LOUDER, times)


@given(parsers.parse("the voice was made softer {times:d} times"), target_fixture="mix")
def voice_was_softer(mix: Mix, times: int) -> Mix:
    return stepped_again(mix, Direction.SOFTER, times)


@when("the voice is made louder", target_fixture="outcome")
def voice_louder(mix: Mix) -> Mix | AtLimit:
    return trimmed(mix, Kind.VOICE, Direction.LOUDER)


@when("the voice is made softer", target_fixture="outcome")
def voice_softer(mix: Mix) -> Mix | AtLimit:
    return trimmed(mix, Kind.VOICE, Direction.SOFTER)


@when("the programs are made louder", target_fixture="outcome")
def programs_louder(mix: Mix) -> Mix | AtLimit:
    return trimmed(mix, Kind.PROGRAMS, Direction.LOUDER)


@when("the mix starts again", target_fixture="mix")
def mix_starts_again(mix: Mix) -> Mix:
    return empty_mix(channels=mix.channels, ducking=RULES, held=None)


@when(parsers.parse("the voice's gain is reloaded as {gain:g}"), target_fixture="mix")
def gain_reloaded(mix: Mix, gain: float) -> Mix:
    return reloaded(mix, gain=gain)


@when(parsers.parse("the voice's ceiling is reloaded as {ceiling:g} dB"), target_fixture="mix")
def ceiling_reloaded(mix: Mix, ceiling: float) -> Mix:
    return reloaded(mix, ceiling=ceiling)


@when("the bridge talks", target_fixture="mix")
def bridge_talks_now(mix: Mix) -> Mix:
    return queue(mix, Kind.VOICE, sound(LONG))


@then(parsers.parse("the bridge's voice is heard at {level:g}"))
def voice_heard_at(mix: Mix, outcome: Mix | AtLimit | None, level: float) -> None:
    assert loudness(current(mix, outcome)) == pytest.approx(level, abs=0.01)


@then("the order is refused at the ceiling")
def refused_at_ceiling(outcome: Mix | AtLimit | None) -> None:
    assert isinstance(outcome, AtLimit)
    assert outcome.bound is Bound.CEILING


@then("the order is refused at the floor")
def refused_at_floor(outcome: Mix | AtLimit | None) -> None:
    assert isinstance(outcome, AtLimit)
    assert outcome.bound is Bound.FLOOR


@given("an alarm rings", target_fixture="mix")
def alarm(mix: Mix) -> Mix:
    return queue(mix, Kind.ALARM, sound(LONG))


@given(parsers.parse("an alarm rings for {seconds:g} s"), target_fixture="mix")
def alarm_for(mix: Mix, seconds: float) -> Mix:
    return queue(mix, Kind.ALARM, sound(seconds))


@given("a notification beeps", target_fixture="mix")
def notification(mix: Mix) -> Mix:
    return queue(mix, Kind.NOTIFICATION, sound(LONG))


@given(parsers.parse("the {channel} has a gain of {gain:g}"), target_fixture="mix")
def gain_of(mix: Mix, channel: str, gain: float) -> Mix:
    return treated(mix, channel, gain=gain)


@given(parsers.parse("the {channel} {behaviour} during a pause"), target_fixture="mix")
def pausing_of(mix: Mix, channel: str, behaviour: str) -> Mix:
    return treated(mix, channel, pausing=PAUSINGS[behaviour])


@given(parsers.parse("listening was paused for {seconds:g} s"), target_fixture="mix")
def listening_was_paused(mix: Mix, seconds: float) -> Mix:
    return paused_for(mix, seconds)


@when(parsers.parse("listening is paused for {seconds:g} s"), target_fixture="mix")
def listening_paused(mix: Mix, seconds: float) -> Mix:
    return paused_for(mix, seconds)


@when(parsers.parse("listening resumes for {seconds:g} s"), target_fixture="mix")
def listening_resumes(mix: Mix, seconds: float) -> Mix:
    return resumed_for(mix, seconds)


@then(parsers.parse("the alarm plays at {level:g}"))
def alarm_at(mix: Mix, level: float) -> None:
    assert mix.levels[Kind.ALARM].level == pytest.approx(level, abs=1e-6)


@then(parsers.parse("the notification plays at {level:g}"))
def notification_at(mix: Mix, level: float) -> None:
    assert mix.levels[Kind.NOTIFICATION].level == pytest.approx(level, abs=1e-6)


@then(parsers.parse("the alarm has played {seconds:g} s"))
def alarm_played(mix: Mix, seconds: float) -> None:
    assert played(mix, Kind.ALARM) == pytest.approx(seconds, abs=1.5 / RATE)


@then(parsers.parse("the hold music is heard at {level:g}"))
@then(parsers.parse("the programs are heard at {level:g}"))
def heard_at(mix: Mix, outcome: Mix | AtLimit | None, level: float) -> None:
    assert loudness(current(mix, outcome)) == pytest.approx(level, abs=0.01)


@given("the clip is set aside", target_fixture="mix")
def clip_set_aside(mix: Mix) -> Mix:
    return set_aside(mix, Kind.CLIP, aside=True)


@given("the clip is brought back", target_fixture="mix")
def clip_brought_back(mix: Mix) -> Mix:
    return set_aside(mix, Kind.CLIP, aside=False)


@given("the clip is stopped", target_fixture="mix")
def clip_stopped(mix: Mix) -> Mix:
    return stop(mix, Kind.CLIP)


@given("the voice is stopped", target_fixture="mix")
def voice_stopped(mix: Mix) -> Mix:
    return stop(mix, Kind.VOICE)


@given("the hold music plays", target_fixture="mix")
def hold_music(mix: Mix) -> Mix:
    return queue(mix, Kind.HOLD_MUSIC, sound(LONG))


@given("the programs sound", target_fixture="mix")
def tools(mix: Mix) -> Mix:
    return queue(mix, Kind.PROGRAMS, sound(LONG))


@given(parsers.parse("the programs sounded for {seconds:g} s"), target_fixture="mix")
def tools_sounded(mix: Mix, seconds: float) -> Mix:
    return passed(queue(mix, Kind.PROGRAMS, sound(seconds)), seconds)


@given("a clip plays", target_fixture="mix")
def clip(mix: Mix) -> Mix:
    return queue(mix, Kind.CLIP, sound(LONG))


@given(parsers.parse("a clip of {seconds:g} s plays"), target_fixture="mix")
def clip_of(mix: Mix, seconds: float) -> Mix:
    return queue(mix, Kind.CLIP, sound(seconds))


@given("the bridge talks", target_fixture="mix")
def bridge_talks(mix: Mix) -> Mix:
    return queue(mix, Kind.VOICE, sound(LONG))


@given(parsers.parse("the bridge says {seconds:g} s"), target_fixture="mix")
def bridge_says(mix: Mix, seconds: float) -> Mix:
    return queue(mix, Kind.VOICE, sound(seconds))


@given("a clip follows it", target_fixture="mix")
def clip_follows(mix: Mix) -> Mix:
    return queue(mix, Kind.CLIP, sound(LONG))


@given(parsers.parse("{seconds:g} s passed"), target_fixture="mix")
def time_passed(mix: Mix, seconds: float) -> Mix:
    return passed(mix, seconds)


@given("the bridge's next sentence follows it", target_fixture="mix")
def next_sentence(mix: Mix) -> Mix:
    return queue(mix, Kind.VOICE, sound(1.0))


@given(parsers.parse("the speaker talked for {seconds:g} s"), target_fixture="mix")
def speaker_talked(mix: Mix, seconds: float) -> Mix:
    return talking(mix, seconds)


@when(parsers.parse("{seconds:g} s pass"), target_fixture="mix")
def time_passes(mix: Mix, seconds: float) -> Mix:
    return passed(mix, seconds)


@when(parsers.parse("the speaker talks for {seconds:g} s"), target_fixture="mix")
def speaker_talks(mix: Mix, seconds: float) -> Mix:
    return talking(mix, seconds)


@when(parsers.parse("nobody speaks for {seconds:g} s"), target_fixture="mix")
def nobody_speaks(mix: Mix, seconds: float) -> Mix:
    return quiet(mix, seconds)


@when("the voice and the clip are stopped", target_fixture="mix")
def voice_and_clip_stopped(mix: Mix) -> Mix:
    return stop(mix, Kind.VOICE)


@then("what plays in turn is paused")
def in_turn_paused(mix: Mix) -> None:
    assert turn_paused(mix)


@then("what plays in turn is not paused")
def in_turn_not_paused(mix: Mix) -> None:
    assert not turn_paused(mix)


@then(parsers.parse("the hold music plays at {level:g}"))
def music_at(mix: Mix, level: float) -> None:
    assert mix.levels[Kind.HOLD_MUSIC].level == pytest.approx(level, abs=1e-6)


@then(parsers.parse("the programs play at {level:g}"))
def tools_at(mix: Mix, level: float) -> None:
    assert mix.levels[Kind.PROGRAMS].level == pytest.approx(level, abs=1e-6)


@then(parsers.parse("the clip plays at {level:g}"))
def clip_at(mix: Mix, level: float) -> None:
    assert mix.levels[Kind.CLIP].level == pytest.approx(level, abs=1e-6)


@then(parsers.parse("the clip has played {seconds:g} s"))
def clip_played(mix: Mix, seconds: float) -> None:
    assert played(mix, Kind.CLIP) == pytest.approx(seconds, abs=1.5 / RATE)


@then(parsers.parse("the hold music has played {seconds:g} s"))
def music_played(mix: Mix, seconds: float) -> None:
    assert played(mix, Kind.HOLD_MUSIC) == pytest.approx(seconds, abs=1.5 / RATE)


@then(parsers.parse("the programs have played {seconds:g} s"))
def tools_played(mix: Mix, seconds: float) -> None:
    assert played(mix, Kind.PROGRAMS) == pytest.approx(seconds, abs=1.5 / RATE)


@then("the bridge has said nothing yet")
def bridge_silent(mix: Mix) -> None:
    assert mix.sounds[Kind.VOICE].position == 0


@then(parsers.parse("the bridge has said {seconds:g} s"))
def bridge_said(mix: Mix, seconds: float) -> None:
    assert played(mix, Kind.VOICE) == pytest.approx(seconds, abs=1.5 / RATE)


@then(parsers.parse("the {channel} are hushed"))
def channel_hushed(mix: Mix, channel: str) -> None:
    assert KINDS[channel] in hushed(mix)


@then(parsers.parse("the {channel} are not hushed"))
@then(parsers.parse("the {channel} is not hushed"))
def channel_not_hushed(mix: Mix, channel: str) -> None:
    assert KINDS[channel] not in hushed(mix)
