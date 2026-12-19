import math
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final

import anyio
from aican_audio.limiting import limiter
from aican_kernel.events import Ready
from aican_transport.audio import RATE
from aican_transport.received import Frame

from aican.entrypoints.control.direct_orders import direct_orders_of
from aican.entrypoints.control.local import Local, entered_local, open_listeners, taken_orders
from aican.entrypoints.control.orders import AskedOfTheConversation
from aican.entrypoints.conversation.call import call_ended, call_failed, call_left, call_started
from aican.entrypoints.conversation.mouth import base_mouth
from aican.entrypoints.conversation.updates import AssistantSide, relay_updates
from aican.entrypoints.hearing.heard import HearingSide
from aican.entrypoints.hearing.hearing import Recognizing
from aican.entrypoints.hearing.input_processing import Processing, aligning_of, opened_input_processor
from aican.entrypoints.hearing.listening import HearingPorts, ears_of, entered_ports
from aican.entrypoints.lifecycle import Retirements, Switched, Watch, draining_of, switched, watching
from aican.entrypoints.pipeline import (
    BeforeTheAgent,
    Kit,
    Pipeline,
    SideChannels,
    Tunable,
    heard_through,
    reference_loop,
)
from aican.entrypoints.recording import opened_recording
from aican.entrypoints.reloading import rebuilt_into_the_mouth, retune
from aican.entrypoints.running import Running
from aican.entrypoints.side_channels import Recorded, Reporting, RunTold, stalls_told, telemetry_opened
from aican.entrypoints.speaking.audio_out import AudioOut, fed_into_the_mix
from aican.entrypoints.speaking.background import entered_music
from aican.entrypoints.speaking.effects import CLIP, ChannelEffects, EffectedRecordings, entered_effects
from aican.entrypoints.speaking.mixing import Levels, mix_of, told_hushes, told_pauses
from aican.entrypoints.speaking.speech import SPEECH_SYNTHESIS, Revoicing, Voices, opened_speech
from aican.entrypoints.speaking.text_stages import reply_stages
from aican.entrypoints.speaking.tool_sound import channel_aliases, entries
from aican.entrypoints.speaking.tool_sound import entered as tool_sound_entered
from aican.entrypoints.speaking.voicing import VOICE, AfterTheAgent, Spoken, entered_speakers
from aican.entrypoints.speaking.waking import said_to_start
from aican.entrypoints.transport import Exchange, TransportSwitch, with_pauses
from aican.entrypoints.understanding.acknowledging import AcknowledgementKit
from aican.entrypoints.understanding.routing import entered_understanding, route_finder
from aican.entrypoints.understanding.text_stages import text_stages
from aican.features.control.abilities.recognize_orders.implementation.follow_hushes import follow_hushes
from aican.features.conversation.abilities.hold_conversation.implementation.hold_conversation import (
    Mouth,
    hold_conversation,
)
from aican.features.conversation.domain.turn_taking import Event
from aican.features.hearing.abilities.listen.implementation.listen import Tuning, listen
from aican.features.hearing.abilities.transcribe.implementation.transcribe import (
    Rescuing,
    Transcription,
    transcribe_utterances,
)
from aican.features.hearing.domain.utterance import Dismissed
from aican.features.speaking.abilities.mix.domain.channels import Kind
from aican.features.speaking.abilities.mix.implementation.player import Player
from aican.features.speaking.abilities.play_clip.implementation.clip_file import ClipStream

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable

    from aican_encoder.ports import Scores
    from aican_kernel.bus import Bus
    from aican_local_control.choices import TransportChoice
    from aican_speech.ports import Synthesis
    from aican_tool_sound.ports import ToolSound
    from anyio.abc import TaskStatus
    from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import Settings
    from aican.entrypoints.speaking.listening import ListeningDesk
    from aican.features.control.abilities.recognize_orders.implementation.recognize_orders import DirectOrders
    from aican.features.control.abilities.take_orders.domain.ports import Bridge
    from aican.features.speaking.abilities.play_clip.domain.ports import Clips
    from aican.features.understanding.abilities.understand.implementation.understand import Understanding

PATIENCE: Final = 0.05


@dataclass(frozen=True, slots=True, kw_only=True)
class Conversing:
    retune: Callable[[Settings], Awaitable[Settings]]
    started: Callable[[], Awaitable[None]]
    ended: Callable[[], Awaitable[None]]
    failed: Callable[[], Awaitable[None]]
    leave: Callable[[], Awaitable[None]]


@dataclass(frozen=True, slots=True, kw_only=True)
class Wiring:
    transport: TransportSwitch
    exchange: Exchange
    spoke: Callable[[], None]
    called: Callable[[], None]
    bus: Bus
    clips: Clips
    listening: ListeningDesk
    choose_transport: Callable[[str], Awaitable[TransportChoice]]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Flows:
    events_in: MemoryObjectSendStream[Event]
    events_out: MemoryObjectReceiveStream[Event]
    frames_in: MemoryObjectSendStream[Frame]
    frames_out: MemoryObjectReceiveStream[Frame]
    utterances_in: MemoryObjectSendStream[bytes | Dismissed]
    utterances_out: MemoryObjectReceiveStream[bytes | Dismissed]
    tunings_in: MemoryObjectSendStream[Tuning]
    tunings_out: MemoryObjectReceiveStream[Tuning]
    rebuilds_in: MemoryObjectSendStream[Mouth]
    rebuilds_out: MemoryObjectReceiveStream[Mouth]
    hushes_in: MemoryObjectSendStream[frozenset[str]]
    hushes_out: MemoryObjectReceiveStream[frozenset[str]]


@asynccontextmanager
async def _flows() -> AsyncGenerator[_Flows]:
    events_in, events_out = anyio.create_memory_object_stream[Event](math.inf)
    frames_in, frames_out = anyio.create_memory_object_stream[Frame](math.inf)
    utterances_in, utterances_out = anyio.create_memory_object_stream[bytes | Dismissed](math.inf)
    tunings_in, tunings_out = anyio.create_memory_object_stream[Tuning](math.inf)
    rebuilds_in, rebuilds_out = anyio.create_memory_object_stream[Mouth](math.inf)
    hushes_in, hushes_out = anyio.create_memory_object_stream[frozenset[str]](math.inf)
    async with (
        events_in,
        events_out,
        frames_in,
        frames_out,
        utterances_in,
        utterances_out,
        tunings_in,
        tunings_out,
        rebuilds_in,
        rebuilds_out,
        hushes_in,
        hushes_out,
    ):
        yield _Flows(
            events_in=events_in,
            events_out=events_out,
            frames_in=frames_in,
            frames_out=frames_out,
            utterances_in=utterances_in,
            utterances_out=utterances_out,
            tunings_in=tunings_in,
            tunings_out=tunings_out,
            rebuilds_in=rebuilds_in,
            rebuilds_out=rebuilds_out,
            hushes_in=hushes_in,
            hushes_out=hushes_out,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class _Entered:
    local: Local
    orders: DirectOrders
    levels: Levels
    recording: Recorded
    tool_sound: ToolSound | None
    effects: ChannelEffects
    input_processing: Processing
    voice_watch: Watch
    voice: Switched[Synthesis]
    ports: HearingPorts
    telemetry: Reporting
    spoken: Spoken
    scores: Switched[Scores]
    understanding: Understanding


async def _entered(
    adapters: AsyncExitStack,
    language: LanguagePack,
    bridge: Bridge,
    running: Running,
    wiring: Wiring,
) -> _Entered:
    settings, bus = running.settings, wiring.bus
    voice_watch = await adapters.enter_async_context(watching(bus, SPEECH_SYNTHESIS))
    voice = await adapters.enter_async_context(
        switched(opened_speech(settings, language, bus.publish), draining_of(settings, SPEECH_SYNTHESIS))
    )
    running.said_to_start = await said_to_start(settings, language, voice.current, wiring.exchange)
    scores, understanding = await entered_understanding(adapters, settings, language, bus, running.writes_words)
    local = await entered_local(
        adapters, taken_orders(bridge, wiring.choose_transport, running), running, language, bus
    )
    levels = Levels(player=None)
    orders = direct_orders_of(local, settings, levels, wiring.called, running)
    recording = Recorded(
        switch=await adapters.enter_async_context(
            switched(opened_recording(settings.recording, bus.publish), draining_of(settings, "recording"))
        )
    )
    tool_sound = await tool_sound_entered(adapters, settings.tool_sound, bus.publish)
    effects = await entered_effects(adapters, settings.channels, drain_after=settings.drain_after, publish=bus.publish)
    input_processing = Processing(
        await adapters.enter_async_context(
            switched(
                opened_input_processor(settings.input_processing, bus.publish),
                draining_of(settings, "input_processing"),
            )
        ),
        aligning_of(settings),
        RATE,
    )
    ports = await entered_ports(adapters, settings, bus)
    running.told = RunTold(
        hearing=ports.attributes(), speech=voice.current.attributes, assistant=running.told.assistant
    )
    telemetry = Reporting(
        switch=await adapters.enter_async_context(
            switched(telemetry_opened(settings, running.told, bus), draining_of(settings, "telemetry"))
        )
    )
    spoken = await entered_speakers(
        adapters,
        settings,
        AcknowledgementKit(language=language, voices=Voices(voice.current), telemetry=telemetry),
        bus,
    )
    return _Entered(
        local=local,
        orders=orders,
        levels=levels,
        recording=recording,
        tool_sound=tool_sound,
        effects=effects,
        input_processing=input_processing,
        voice_watch=voice_watch,
        voice=voice,
        ports=ports,
        telemetry=telemetry,
        spoken=spoken,
        scores=scores,
        understanding=understanding,
    )


def _before_the_agent(language: LanguagePack, entered: _Entered) -> BeforeTheAgent:
    understanding = entered.understanding
    return BeforeTheAgent(
        ports=entered.ports,
        stages=text_stages(language, entered.orders),
        orders=entered.orders,
        understanding=understanding,
        scores=entered.scores,
        acknowledging=entered.spoken.acknowledging,
        route_of=route_finder(understanding),
    )


def _after_the_agent(language: LanguagePack, entered: _Entered, clips: Clips, bus: Bus) -> AfterTheAgent:
    voices = entered.spoken.voices
    return AfterTheAgent(
        voices=voices,
        revoicing=Revoicing(voices, entered.voice, partial(bus.publish, Ready(brick=VOICE))),
        announcements=entered.spoken.announcements,
        recordings=EffectedRecordings(
            recordings=ClipStream(source=clips, rate=RATE), started=partial(entered.effects.started, CLIP)
        ),
        stages=reply_stages(language),
    )


async def _entered_audio_out(
    adapters: AsyncExitStack, settings: Settings, player: Player, entered: _Entered, bus: Bus
) -> AudioOut:
    return AudioOut(
        player=player,
        music=await entered_music(adapters, settings, player.output(Kind.HOLD_MUSIC), entered.effects, bus.publish),
        effects=entered.effects,
        tool_sound=entered.tool_sound,
        entries=entries(settings.tools),
    )


def _run(tunable: Tunable, flows: _Flows, settings: Settings, spoke: Callable[[], None]) -> None:
    pipeline, sides, language, tasks = tunable.kit.pipeline, tunable.kit.sides, tunable.kit.language, tunable.tasks
    before, audio_out = pipeline.before_the_agent, pipeline.audio_out
    hearing = HearingSide(
        events=flows.events_in,
        utterances=flows.utterances_in,
        running=tunable.running,
        player=audio_out.player,
        before=before,
        language=language,
        voices=pipeline.after_the_agent.voices,
        spoke=spoke,
    )
    pipeline.exchange.frames = heard_through(pipeline, sides.recording, flows.frames_in.send)
    pipeline.exchange.stalled = stalls_told(sides.telemetry)
    pipeline.exchange.outgoing = audio_out.player
    _ = tasks.start_soon(pipeline.audio_in.follow)
    _ = tasks.start_soon(
        listen,
        ears_of(settings, RATE, before.ports),
        with_pauses(flows.frames_out, PATIENCE),
        hearing.heard,
        anyio.current_time,
        flows.tunings_out,
    )
    _ = tasks.start_soon(
        transcribe_utterances,
        Transcription(
            recognizer=Recognizing(switch=before.ports.recognizer),
            rate=RATE,
            language=language.code,
            written=tunable.running.writes_words,
        ),
        flows.utterances_out,
        hearing.transcribed,
        Rescuing(keeps=hearing.keeps, tell=hearing.told),
    )
    _ = tasks.start_soon(hold_conversation, tunable.base, flows.events_out, flows.events_in.clone(), flows.rebuilds_out)
    _ = tasks.start_soon(
        relay_updates, pipeline.agent, pipeline.after_the_agent.stages, flows.events_in, sides.telemetry
    )


async def converse(
    settings: Settings,
    language: LanguagePack,
    side: AssistantSide,
    wiring: Wiring,
    *,
    task_status: TaskStatus[Conversing] = anyio.TASK_STATUS_IGNORED,
) -> None:
    bus = wiring.bus
    running = Running(
        settings=settings,
        told=RunTold(hearing={}, speech={}, assistant=side.attributes),
        unanswered_after=side.unanswered_after,
    )

    async with _flows() as flows, AsyncExitStack() as adapters:
        orders = AskedOfTheConversation(events=flows.events_in)
        entered = await _entered(adapters, language, orders, running, wiring)
        player = Player(
            clock=anyio.current_time,
            master=limiter(ceiling=settings.master.ceiling, rate=RATE),
            reference=reference_loop(entered.input_processing, entered.recording),
            pauses=told_pauses(flows.events_in),
            hushes=told_hushes(flows.hushes_in),
            mix=mix_of(settings, RATE),
        )
        entered.levels.player = player
        superseded = Retirements()
        pipeline = Pipeline(
            transport=wiring.transport,
            exchange=wiring.exchange,
            audio_in=entered.input_processing,
            before_the_agent=_before_the_agent(language, entered),
            agent=side,
            after_the_agent=_after_the_agent(language, entered, wiring.clips, bus),
            audio_out=await _entered_audio_out(adapters, settings, player, entered, bus),
            superseded=superseded,
        )
        sides = SideChannels(
            bus=bus,
            telemetry=entered.telemetry,
            recording=entered.recording,
            local=entered.local,
            voice_watch=entered.voice_watch,
        )
        wiring.listening.music = pipeline.audio_out.music
        kit = Kit(pipeline=pipeline, sides=sides, language=language)
        readies = await adapters.enter_async_context(bus.subscribed(Ready))
        tasks = await adapters.enter_async_context(anyio.create_task_group())
        tunable = Tunable(
            kit=kit,
            running=running,
            tunings=flows.tunings_in,
            events=flows.events_in,
            base=base_mouth(settings, kit, running),
            rebuilds=flows.rebuilds_in,
            tasks=tasks,
        )

        _run(tunable, flows, settings, wiring.spoke)
        fed_into_the_mix(tasks, pipeline.audio_out)
        _ = tasks.start_soon(pipeline.audio_out.music.background.run)
        _ = tasks.start_soon(follow_hushes, flows.hushes_out, entered.orders, channel_aliases(settings.tools))
        _ = tasks.start_soon(rebuilt_into_the_mouth, readies, tunable)
        await open_listeners(sides.local, settings, bus)
        task_status.started(
            Conversing(
                retune=partial(retune, tunable),
                started=partial(call_started, tunable),
                ended=partial(call_ended, tunable),
                failed=partial(call_failed, tunable),
                leave=partial(call_left, tunable),
            )
        )
