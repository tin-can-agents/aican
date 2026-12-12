from typing import Final

import anyio
import pytest
from aican_acknowledgement.ports import Voice
from aican_kernel.events import Ready

from aican.configuration.language import LanguagePack, language_pack
from aican.configuration.settings import Settings
from aican.entrypoints.hearing.hearing import end_of_turn_of
from aican.entrypoints.lifecycle import unheard
from aican.entrypoints.reloading import CLIPS, rebuilt_into_the_mouth, retune
from aican.entrypoints.speaking.mixing import channels_of
from aican.entrypoints.speaking.speech import SPEECH_SYNTHESIS, opened_speech
from aican.entrypoints.speaking.voicing import VOICE
from aican.features.control.abilities.recognize_orders.domain.repertoire import Repertoire, ToolCommands
from aican.features.conversation.domain.turn_taking import (
    Rebuilt,
    Reconfigured,
    TransportKept,
    TransportSwitchAsked,
    TransportSwitched,
    TurnSettings,
)
from tests.entrypoints.conftest import SettingsOf, Voiced, Wire, Wired, speech_server, taken

pytestmark = pytest.mark.anyio

AGENT: Final[dict[str, object]] = {"adapter": "acp", "acp": {"command": "agent", "unanswered_after": 4.0}}


async def reloaded(wired: Wired, loaded: Settings) -> tuple[Settings, list[str]]:
    async with wired.bus.subscribed(Ready) as readies:
        settings = await retune(wired.tunable, loaded)
        return settings, [event.brick for event in taken(readies)]


async def test_a_reload_hands_its_settings_to_turn_taking_and_to_the_listening(
    wire: Wire, settings_of: SettingsOf
) -> None:
    loaded = settings_of(hold_music={"adapter": "none", "delay": 9.0})
    async with wire() as wired:
        _ = await reloaded(wired, loaded)
        assert (taken(wired.events), len(taken(wired.tunings))) == (
            [
                Reconfigured(
                    settings=TurnSettings(
                        end_of_turn=end_of_turn_of(loaded.end_of_turn),
                        hold_music_delay=9.0,
                        unanswered_after=30.0,
                        answered_most_words=5,
                    )
                )
            ],
            1,
        )


async def test_a_reload_without_a_brick_to_rebuild_is_taken_whole(wire: Wire, settings_of: SettingsOf) -> None:
    loaded = settings_of(hold_music={"adapter": "none", "delay": 9.0})
    async with wire() as wired:
        assert await reloaded(wired, loaded) == (loaded, [])


async def test_a_reload_becomes_what_the_next_one_is_compared_with(wire: Wire, settings_of: SettingsOf) -> None:
    loaded = settings_of(hold_music={"adapter": "none", "delay": 9.0})
    async with wire() as wired:
        _ = await reloaded(wired, loaded)
        assert wired.settings == loaded


async def test_a_reload_tunes_the_mix_under_way(wire: Wire, settings_of: SettingsOf) -> None:
    loaded = settings_of(channels={"clip": {"gain": 0.25}})
    async with wire() as wired:
        _ = await reloaded(wired, loaded)
        assert wired.pipeline.audio_out.player.mix.channels == channels_of(loaded.channels)


@pytest.mark.parametrize(("ceiling", "replaced"), [(-1.0, False), (-2.0, True)])
async def test_a_reload_replaces_the_master_when_its_ceiling_changed(
    wire: Wire, settings_of: SettingsOf, ceiling: float, *, replaced: bool
) -> None:
    async with wire(master={"ceiling": -1.0}) as wired:
        master = wired.pipeline.audio_out.player.master
        _ = await reloaded(wired, settings_of(master={"ceiling": ceiling}))
        assert (wired.pipeline.audio_out.player.master is not master) is replaced


async def test_a_reload_reads_the_wait_of_the_assistant_again(wire: Wire, settings_of: SettingsOf) -> None:
    async with wire() as wired:
        _ = await reloaded(wired, settings_of(assistant=AGENT))
        assert wired.tunable.running.unanswered_after == 4.0


def least_words_of(wired: Wired) -> dict[str, int]:
    return {route.name: route.least_words for route in wired.pipeline.before_the_agent.understanding.routes}


async def test_a_reload_gives_the_end_route_its_new_least_words(wire: Wire, settings_of: SettingsOf) -> None:
    async with wire() as wired:
        _ = await reloaded(wired, settings_of(understanding={"end_least_words": 4}))
        assert least_words_of(wired)["end"] == 4


def least_confidences_of(wired: Wired) -> dict[str, float | None]:
    return {route.name: route.least_confidence for route in wired.pipeline.before_the_agent.understanding.routes}


async def test_a_reload_gives_the_end_route_its_new_least_confidence(wire: Wire, settings_of: SettingsOf) -> None:
    async with wire() as wired:
        _ = await reloaded(wired, settings_of(understanding={"end_least_confidence": -0.5}))
        assert least_confidences_of(wired)["end"] == -0.5


async def test_the_clips_that_changed_are_told_ready(wire: Wire, settings_of: SettingsOf) -> None:
    loaded = settings_of(clips={"source": {"adapter": "none"}})
    async with wire(clips={"source": {"adapter": "before"}}) as wired:
        _, ready = await reloaded(wired, loaded)
    assert ready[-1:] == [CLIPS]


async def voice_of(settings: Settings, language: LanguagePack) -> Voiced:
    async with opened_speech(settings, language, unheard) as synthesis:
        return Voiced(fingerprint=synthesis.fingerprint)


async def test_a_voice_that_sounds_the_same_is_told_ready_at_once(wire: Wire, settings_of: SettingsOf) -> None:
    async with speech_server() as url:
        loaded = settings_of(speech_synthesis={"openai": {"url": url, "health": ""}})
        async with wire(engine=await voice_of(loaded, language_pack("en"))) as wired:
            _, ready = await reloaded(wired, loaded)
    assert ready[-1] == VOICE


async def test_a_reload_delays_the_reference_by_the_table_of_the_transport(wire: Wire, settings_of: SettingsOf) -> None:
    loaded = settings_of(transport={"adapter": "loopback", "loopback": {"reference_delay": 0.2}})
    async with wire() as wired:
        _ = await reloaded(wired, loaded)
        assert wired.pipeline.audio_in.processing.alignment.delay == pytest.approx(0.2)


async def test_effects_and_an_input_processor_that_cannot_start_leave_the_running_ones(
    wire: Wire, settings_of: SettingsOf
) -> None:
    loaded = settings_of(
        input_processing={"adapter": "no-such-processor"}, channels={"clip": {"effects": {"adapter": "no-such-effect"}}}
    )
    async with wire() as wired:
        running = wired.settings
        assert await reloaded(wired, loaded) == (running, [])


async def rebuilt(wired: Wired, *bricks: str) -> None:
    async with wired.bus.subscribed(Ready) as readies, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(rebuilt_into_the_mouth, readies, wired.tunable)
        for brick in bricks:
            await wired.bus.publish(Ready(brick=brick))
        await anyio.wait_all_tasks_blocked()
        tasks.cancel_scope.cancel()


@pytest.mark.parametrize("brick", [VOICE, CLIPS])
async def test_a_brick_of_the_mouth_rebuilt_gives_it_a_new_one(wire: Wire, brick: str) -> None:
    async with wire() as wired:
        await rebuilt(wired, brick)
        assert (len(taken(wired.rebuilds)), taken(wired.events)) == (1, [Rebuilt()])


async def test_another_brick_rebuilt_leaves_the_mouth_alone(wire: Wire) -> None:
    async with wire() as wired:
        await rebuilt(wired, "tool_sound")
        assert (taken(wired.rebuilds), taken(wired.events)) == ([], [])


async def test_a_speech_server_that_answers_again_has_the_clips_voiced(wire: Wire) -> None:
    prepared: list[str] = []

    async def prepare(voice: Voice, /, *, live: str) -> None:
        prepared.append(f"{voice.fingerprint} while {live} speaks")

    async with wire() as wired:
        voices = wired.pipeline.after_the_agent.voices
        async with voices.following(prepare):
            voices.ready = True
            await rebuilt(wired, SPEECH_SYNTHESIS)
            await anyio.wait_all_tasks_blocked()
    assert prepared == ["voiced while voiced speaks"]


async def test_a_reload_takes_what_the_bridge_runs_by_itself_and_what_undoes_it(
    wire: Wire, settings_of: SettingsOf
) -> None:
    lamp = {"alias": "lamp", "command": "lamp"}
    changed = {"auto": {"on": True, "off": True}, "undo": {"on": "off"}}
    async with wire(tools=[lamp]) as wired:
        orders = wired.pipeline.before_the_agent.orders
        orders.repertoire = Repertoire(
            tools=(ToolCommands(alias="lamp", commands=(), auto={}, undo={}, orders={}),), standards=()
        )
        _ = await reloaded(wired, settings_of(tools=[lamp | changed]))
        (tool,) = orders.repertoire.tools
    assert {"auto": tool.auto, "undo": tool.undo} == changed


MUMBLE: Final[dict[str, object]] = {"adapter": "mumble", "mumble": {"reference_delay": 0.6}}
LOOPBACK: Final[dict[str, object]] = {"adapter": "loopback", "loopback": {"reference_delay": 0.2, "visits": [60.0]}}
UNOPENED: Final[dict[str, object]] = {"adapter": "loopback", "loopback": {"gain": -1.0}}


async def handed_over(wired: Wired) -> None:
    await anyio.wait_all_tasks_blocked()
    wired.pipeline.transport.carrier.handed_over()


async def switched_to(wired: Wired, loaded: Settings) -> Settings:
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(handed_over, wired)
        settings = await retune(wired.tunable, loaded)
        tasks.cancel_scope.cancel()
        return settings
    pytest.fail("the reload was cancelled before it ended")


async def test_a_reload_naming_another_transport_takes_it_once_handed_over(wire: Wire, settings_of: SettingsOf) -> None:
    loaded = settings_of(transport=LOOPBACK)
    async with wire(transport=MUMBLE) as wired:
        assert (await switched_to(wired, loaded)).transport == loaded.transport


async def test_a_new_transport_is_told_to_turn_taking_before_the_new_settings(
    wire: Wire, settings_of: SettingsOf
) -> None:
    async with wire(transport=MUMBLE) as wired:
        _ = await switched_to(wired, settings_of(transport=LOOPBACK))
        assert taken(wired.events)[:2] == [TransportSwitchAsked(), TransportSwitched()]


async def test_a_new_transport_tells_the_sleep_whether_it_tells_presence(wire: Wire, settings_of: SettingsOf) -> None:
    async with wire(transport=MUMBLE) as wired:
        _ = await switched_to(wired, settings_of(transport=LOOPBACK))
        assert wired.presence.told == [True]


async def test_a_new_transport_has_the_echo_followed_from_the_delay_of_its_table(
    wire: Wire, settings_of: SettingsOf
) -> None:
    async with wire(transport=MUMBLE) as wired:
        _ = await switched_to(wired, settings_of(transport=LOOPBACK))
        assert wired.pipeline.audio_in.processing.alignment.delay == pytest.approx(0.2)


async def test_a_transport_that_cannot_open_leaves_the_running_one_in_the_settings(
    wire: Wire, settings_of: SettingsOf
) -> None:
    async with wire(transport=MUMBLE) as wired:
        running = wired.settings
        assert (await switched_to(wired, settings_of(transport=UNOPENED))).transport == running.transport


async def test_a_transport_that_cannot_open_is_told_to_turn_taking_as_kept(wire: Wire, settings_of: SettingsOf) -> None:
    async with wire(transport=MUMBLE) as wired:
        _ = await switched_to(wired, settings_of(transport=UNOPENED))
        assert taken(wired.events)[:2] == [TransportSwitchAsked(), TransportKept()]
