import anyio
import pytest
from aican_audio.pcm import SAMPLE_BYTES

from aican.entrypoints.speaking.mixing import Levels, channels_of, ducking_of, held_of, mix_of, told_hushes, told_pauses
from aican.features.conversation.domain.turn_taking import Event, PlaybackPaused, PlaybackResumed
from aican.features.speaking.abilities.mix.domain.channels import Kind, Pausing
from aican.features.speaking.abilities.mix.domain.ducking import DuckingRules
from aican.features.speaking.abilities.mix.domain.levels import FIXED, Trim
from aican.features.speaking.abilities.mix.domain.mixing import empty_mix
from aican.features.speaking.abilities.mix.domain.played import Pause
from tests.entrypoints.conftest import SettingsOf, Wire, taken

pytestmark = pytest.mark.anyio

RATE = 1_000


def test_the_ducking_is_counted_in_samples(settings_of: SettingsOf) -> None:
    settings = settings_of(ducking={"lowered": 0.1, "drop": 0.2, "fade": 0.0001, "quiet": 0.0, "rise": 1.0})
    assert ducking_of(settings.ducking, RATE) == DuckingRules(lowered=0.1, drop=200, fade=1, quiet=0, rise=1000)


def test_the_sound_of_the_tools_held_is_counted_in_bytes(settings_of: SettingsOf) -> None:
    assert held_of(settings_of(tool_sound={"held": 0.5}).tool_sound, RATE) == 500 * SAMPLE_BYTES


def test_the_voice_is_the_one_channel_whose_level_an_order_moves(settings_of: SettingsOf) -> None:
    settings = settings_of(channels={"voice": {"step": 2.0, "ceiling": 4.0, "floor": -8.0}}).channels
    trims = {kind: channel.trim for kind, channel in channels_of(settings).items()}
    assert trims == {**dict.fromkeys(Kind, FIXED), Kind.VOICE: Trim(step=2.0, ceiling=4.0, floor=-8.0)}


@pytest.mark.parametrize(
    ("during_pause", "pausing"),
    [("passes", Pausing.PASSES), ("waits", Pausing.WAITS), ("goes_on_unheard", Pausing.GOES_ON_UNHEARD)],
)
def test_a_channel_behaves_during_a_pause_as_the_settings_say(
    settings_of: SettingsOf, during_pause: str, pausing: Pausing
) -> None:
    settings = settings_of(channels={"clip": {"during_pause": during_pause}}).channels
    assert channels_of(settings)[Kind.CLIP].pausing is pausing


def test_the_mix_starts_empty_with_the_rules_of_the_settings(settings_of: SettingsOf) -> None:
    settings = settings_of()
    assert mix_of(settings, RATE) == empty_mix(
        channels=channels_of(settings.channels),
        ducking=ducking_of(settings.ducking, RATE),
        held=held_of(settings.tool_sound, RATE),
    )


@pytest.mark.parametrize(("ceiling", "moved"), [(3.0, True), (0.0, False)])
async def test_the_level_of_a_channel_moves_until_its_limit(wire: Wire, ceiling: float, *, moved: bool) -> None:
    async with wire(channels={"voice": {"step": 1.0, "ceiling": ceiling, "floor": -1.0}}) as wired:
        assert Levels(player=wired.pipeline.audio_out.player)("voice", louder=True) is moved


async def test_the_level_of_a_channel_moves_both_ways(wire: Wire) -> None:
    async with wire(channels={"voice": {"step": 1.0, "ceiling": 0.0, "floor": -1.0}}) as wired:
        assert Levels(player=wired.pipeline.audio_out.player)("voice", louder=False)


def test_without_a_player_no_level_moves() -> None:
    assert not Levels(player=None)("voice", louder=True)


async def test_the_channels_hushed_are_told_by_their_names() -> None:
    sending, receiving = anyio.create_memory_object_stream[frozenset[str]](1)
    with sending, receiving:
        told_hushes(sending)(frozenset({Kind.PROGRAMS, Kind.CLIP}))
        assert taken(receiving) == [frozenset({"programs", "clip"})]


@pytest.mark.parametrize(
    ("pause", "event"),
    [
        (Pause(paused=True, at=1.0), PlaybackPaused(at=1.0)),
        (Pause(paused=False, at=2.0), PlaybackResumed(at=2.0)),
    ],
)
async def test_a_pause_of_the_playback_is_told_to_the_conversation(pause: Pause, event: Event) -> None:
    sending, receiving = anyio.create_memory_object_stream[Event](1)
    with sending, receiving:
        told_pauses(sending)(pause)
        assert taken(receiving) == [event]
