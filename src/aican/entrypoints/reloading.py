import logging
from typing import TYPE_CHECKING, Final

from aican_audio.limiting import limiter
from aican_kernel.events import Ready
from aican_transport.audio import RATE

from aican.configuration.reload import keeps_adapter, kept
from aican.entrypoints.control.local import rebuilt_local, retuned_repertoire
from aican.entrypoints.conversation.assistant import unanswered_after_of
from aican.entrypoints.conversation.mouth import mouth_of
from aican.entrypoints.hearing.hearing import end_of_turn_of
from aican.entrypoints.hearing.input_processing import aligning_of
from aican.entrypoints.hearing.listening import rebuilt_hearing, tuning_of
from aican.entrypoints.side_channels import RunTold, rebuilt_recording, rebuilt_telemetry
from aican.entrypoints.speaking.audio_out import rebuilt_hold_music
from aican.entrypoints.speaking.mixing import channels_of, ducking_of, held_of
from aican.entrypoints.speaking.speech import SPEECH_SYNTHESIS
from aican.entrypoints.speaking.voicing import VOICE, rebuilt_voice
from aican.entrypoints.transport import switched_transport
from aican.entrypoints.understanding.acknowledging import AcknowledgementKit, rebuilt_acknowledgement
from aican.entrypoints.understanding.routing import rebuilt_understanding, routes_of
from aican.features.conversation.domain.turn_taking import Rebuilt, Reconfigured, TurnSettings

if TYPE_CHECKING:
    from collections.abc import AsyncIterable

    from aican.configuration.settings import Settings
    from aican.entrypoints.pipeline import Tunable

logger = logging.getLogger(__name__)


CLIPS: Final = "clips"
REBUILT_IN_THE_MOUTH: Final = frozenset({VOICE, CLIPS})


async def _send_rebuilt(tunable: Tunable, brick: str) -> None:
    await tunable.kit.sides.bus.publish(Ready(brick=brick))


async def rebuilt_into_the_mouth(readies: AsyncIterable[Ready], tunable: Tunable) -> None:
    async for ready in readies:
        if ready.brick == SPEECH_SYNTHESIS:
            _ = tunable.tasks.start_soon(tunable.kit.pipeline.after_the_agent.voices.refresh)
        if ready.brick in REBUILT_IN_THE_MOUTH:
            await tunable.rebuilds.send(mouth_of(tunable.base, tunable.kit.pipeline))
            await tunable.events.send(Rebuilt())


async def _rebuild_input(tunable: Tunable, running: Settings, settings: Settings) -> Settings:
    pipeline, publish = tunable.kit.pipeline, tunable.kit.sides.bus.publish
    if not await pipeline.audio_in.reload(running.input_processing, aligning_of(settings), publish):
        settings = kept(settings, running, "input_processing")
    return settings


async def _rebuild_transport(tunable: Tunable, running: Settings, settings: Settings) -> Settings:
    pipeline = tunable.kit.pipeline
    transport = await switched_transport(
        pipeline.transport, settings.transport, tunable.events.send, tunable.kit.sides.bus.publish
    )
    taken = settings.model_copy(update={"transport": transport})
    if not keeps_adapter(running.transport, transport):
        pipeline.audio_in.restart(aligning_of(taken))
    return taken


async def _rebuild(tunable: Tunable, running: Settings, settings: Settings) -> Settings:
    kit = tunable.kit
    bus, language, before, after = (
        kit.sides.bus,
        kit.language,
        kit.pipeline.before_the_agent,
        kit.pipeline.after_the_agent,
    )
    settings = await _rebuild_transport(tunable, running, settings)
    heard = await rebuilt_hearing(before.ports, running, settings, bus.publish)
    heard = await rebuilt_understanding(before.scores, language, running, heard, bus)
    heard = await rebuilt_local(kit.sides.local, language, running, heard, bus)
    heard = await _rebuild_input(tunable, running, heard)
    if not await kit.pipeline.audio_out.effects.reload(running.channels, heard.channels):
        heard = kept(heard, running, "channels")
    await rebuilt_hold_music(kit.pipeline.audio_out, running, heard, bus)
    taken, swapped = await rebuilt_voice(after.revoicing, language, (running, heard), bus, tunable.tasks)
    said = RunTold(
        hearing=before.ports.attributes(),
        speech=after.voices.target.attributes,
        assistant=tunable.running.told.assistant,
    )
    told, tunable.running.told = tunable.running.told, said
    taken = await rebuilt_telemetry(kit.sides.telemetry, (running, told), (taken, said), bus)
    taken = await rebuilt_recording(kit.sides.recording, running, taken, bus)
    taken = await rebuilt_acknowledgement(
        before.acknowledging,
        AcknowledgementKit(language=language, voices=after.voices, telemetry=kit.sides.telemetry),
        running,
        taken,
        bus,
    )
    if swapped:
        await _send_rebuilt(tunable, VOICE)
    if running.clips != taken.clips:
        await _send_rebuilt(tunable, CLIPS)
    return taken


async def retune(tunable: Tunable, settings: Settings) -> Settings:
    running = tunable.running.settings
    taken = await _rebuild(tunable, running, settings)
    tunable.running.settings = taken
    if taken.assistant != running.assistant:
        tunable.running.unanswered_after = await unanswered_after_of(taken.assistant, tunable.kit.sides.bus.publish)
    pipeline = tunable.kit.pipeline
    pipeline.audio_out.player.retune(
        channels=channels_of(taken.channels),
        ducking=ducking_of(taken.ducking, RATE),
        held=held_of(taken.tool_sound, RATE),
    )
    if taken.master != running.master:
        pipeline.audio_out.player.master = limiter(ceiling=taken.master.ceiling, rate=RATE)
    orders = pipeline.before_the_agent.orders
    orders.repertoire = retuned_repertoire(orders.repertoire, taken)
    pipeline.before_the_agent.understanding.reroute(routes_of(taken, tunable.kit.language))
    await tunable.tunings.send(tuning_of(taken, pipeline.before_the_agent.ports))
    await tunable.events.send(
        Reconfigured(
            settings=TurnSettings(
                end_of_turn=end_of_turn_of(taken.end_of_turn),
                hold_music_delay=taken.hold_music.delay,
                unanswered_after=tunable.running.unanswered_after,
                answered_most_words=taken.understanding.answered_most_words,
            )
        )
    )
    logger.info(
        "reloaded settings handed to the input processing, listening, transcription, the mix, the voice and turn taking"
    )
    return taken
