from array import array

from hypothesis import given
from hypothesis import strategies as st

from aican.features.speaking.abilities.mix.domain.channels import UNTREATED, Flow, Kind, Pausing, Treatment, channels
from aican.features.speaking.abilities.mix.domain.ducking import DuckingRules
from aican.features.speaking.abilities.mix.domain.mixing import (
    Mix,
    empty_mix,
    hushed,
    pause_listening,
    pull,
    queue,
    queued,
    retuned,
    stop,
)

CHANNELS = channels(UNTREATED)
SOUND = st.lists(st.integers(min_value=-32768, max_value=32767), max_size=12).map(
    lambda values: array("h", values).tobytes()
)
FRAME = st.integers(min_value=1, max_value=6).map(lambda samples: samples * 2)
LAYER = st.sampled_from([Kind.VOICE, Kind.CLIP])
HELD = st.integers(min_value=0, max_value=24)


def mix_of(sounds: list[tuple[Kind, bytes]]) -> Mix:
    mix = empty_mix(channels=CHANNELS, ducking=None, held=None)
    for layer, pcm in sounds:
        mix = queue(mix, layer, pcm)
    return mix


def drained(mix: Mix, size: int) -> bytes:
    pulled, frame = b"", b"-"
    while frame:
        frame, mix = pull(mix, size)
        pulled += frame
    return pulled


@given(st.lists(SOUND), FRAME)
def test_one_layer_plays_its_sounds_unchanged_one_after_the_other(sounds: list[bytes], size: int) -> None:
    whole = b"".join(sounds)
    assert drained(mix_of([(Kind.VOICE, pcm) for pcm in sounds]), size) == whole[: len(whole) - len(whole) % size]


@given(st.lists(st.tuples(LAYER, SOUND)), FRAME)
def test_every_whole_frame_queued_is_pulled(sounds: list[tuple[Kind, bytes]], size: int) -> None:
    mix = mix_of(sounds)
    assert len(drained(mix, size)) == queued(mix) - queued(mix) % size


@given(st.lists(st.tuples(LAYER, SOUND)), FRAME)
def test_a_frame_pulled_leaves_one_frame_less_queued(sounds: list[tuple[Kind, bytes]], size: int) -> None:
    mix = mix_of(sounds)
    frame, rest = pull(mix, size)
    assert queued(rest) == queued(mix) - len(frame)


def tools_of(sounds: list[bytes], held: int) -> Mix:
    mix = empty_mix(channels=CHANNELS, ducking=None, held=held)
    for pcm in sounds:
        mix = queue(mix, Kind.PROGRAMS, pcm)
    return mix


@given(st.lists(SOUND), HELD)
def test_the_tools_never_hold_more_than_their_bound(sounds: list[bytes], held: int) -> None:
    assert queued(tools_of(sounds, held)) <= held


@given(st.lists(st.tuples(LAYER, SOUND)), SOUND)
def test_stopping_the_turn_leaves_only_the_tools(sounds: list[tuple[Kind, bytes]], tools: bytes) -> None:
    assert queued(stop(queue(mix_of(sounds), Kind.PROGRAMS, tools), Kind.VOICE)) == len(tools)


RULES = st.builds(
    DuckingRules,
    lowered=st.floats(min_value=0.0, max_value=0.99),
    drop=st.integers(min_value=1, max_value=100),
    fade=st.integers(min_value=1, max_value=100),
    quiet=st.integers(min_value=0, max_value=100),
    rise=st.integers(min_value=1, max_value=100),
)


@given(st.lists(st.tuples(LAYER, SOUND)), RULES, HELD)
def test_retuning_never_changes_what_is_queued(
    sounds: list[tuple[Kind, bytes]], rules: DuckingRules, held: int
) -> None:
    mix = mix_of(sounds)
    assert queued(retuned(mix, channels=CHANNELS, ducking=rules, held=held)) == queued(mix)


@given(st.lists(st.tuples(LAYER, SOUND)), SOUND, SOUND, FRAME)
def test_stopping_the_alarm_leaves_the_turn_and_the_other_sounds_as_they_were(
    sounds: list[tuple[Kind, bytes]], notification: bytes, alarm: bytes, size: int
) -> None:
    mix = queue(mix_of(sounds), Kind.NOTIFICATION, notification)
    assert drained(stop(queue(mix, Kind.ALARM, alarm), Kind.ALARM), size) == drained(mix, size)


GAINS = st.fixed_dictionaries(
    dict.fromkeys(
        Kind, st.floats(min_value=0.0, max_value=8.0).map(lambda gain: Treatment(gain=gain, pausing=Pausing.PASSES))
    )
)


def treated_mix_of(treatments: dict[Kind, Treatment], sounds: list[tuple[Kind, bytes]]) -> Mix:
    mix = empty_mix(channels=channels(treatments), ducking=None, held=None)
    for layer, pcm in sounds:
        mix = queue(mix, layer, pcm)
    return mix


@given(GAINS, st.lists(st.tuples(st.sampled_from(list(Kind)), SOUND)), FRAME)
def test_every_frame_is_pulled_whole_whatever_the_gains_of_the_channels(
    treatments: dict[Kind, Treatment], sounds: list[tuple[Kind, bytes]], size: int
) -> None:
    frame, _ = pull(treated_mix_of(treatments, sounds), size)
    assert len(frame) in {0, size}


ANY_LAYER = st.sampled_from(list(Kind))


@given(sounds=st.lists(st.tuples(ANY_LAYER, SOUND)), size=FRAME, paused=st.booleans())
def test_only_a_live_channel_is_ever_hushed(*, sounds: list[tuple[Kind, bytes]], size: int, paused: bool) -> None:
    _, mix = pull(pause_listening(mix_of(sounds), paused=paused), size)
    assert all(mix.channels[kind].flow is Flow.LIVE for kind in hushed(mix))
