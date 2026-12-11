import logging
import math
import secrets
from contextlib import AsyncExitStack, asynccontextmanager, nullcontext
from dataclasses import dataclass, replace
from functools import partial
from typing import TYPE_CHECKING, Final, assert_never

import anyio
from aican_audio.limiting import limiter
from aican_audio.pcm import SAMPLE_BYTES
from aican_kernel.adapter import Context
from aican_kernel.events import Ready
from aican_transport.audio import RATE
from aican_transport.received import Frame

from aican.configuration.reload import hold_music_changed, kept, kept_voice, voice_changed
from aican.configuration.telemetry import run_attributes
from aican.entrypoints.adapters import section_of
from aican.entrypoints.control.orders import (
    AskedOfTheConversation,
    Calling,
    Players,
    no_grammar,
    opened_grammar,
    opened_local_control,
    opened_tool_calls,
    opened_tool_watch,
    standards_of,
    switched_to,
    tool_calls_of,
    vocabulary_of,
    watched_tools,
)
from aican.entrypoints.control.orders import (
    Recognizing as RecognizingOrders,
)
from aican.entrypoints.control.tool_launch import runnable_with
from aican.entrypoints.control.tools import (
    accepted_commands,
    accepted_tools,
    declared_tools,
    stale_sheet_warning,
    stale_sheets,
    waiting_notice,
)
from aican.entrypoints.conversation.assistant import unanswered_after_of
from aican.entrypoints.hearing.hearing import (
    Detecting,
    Judging,
    Recognizing,
    end_of_turn_of,
    opened_transcriber,
    opened_turn_detector,
    opened_voice_detector,
    refusal_of,
)
from aican.entrypoints.hearing.input_processing import Processing, opened_input_processor
from aican.entrypoints.lifecycle import Draining, Refusal, Retirements, Switched, Watch, published, switched, watching
from aican.entrypoints.recording import RECORDING, opened_recording
from aican.entrypoints.speaking.effects import CLIP, ChannelEffects, EffectedRecordings, EffectedSound, entered_effects
from aican.entrypoints.speaking.hold_music import music_opened
from aican.entrypoints.speaking.speech import (
    SPEECH_SYNTHESIS,
    Revoicing,
    Voices,
    opened_speech,
    voice_of,
    voice_streamed,
)
from aican.entrypoints.speaking.tool_sound import KINDS, EntrySound, channel_aliases, entries
from aican.entrypoints.speaking.tool_sound import entered as tool_sound_entered
from aican.entrypoints.telemetry import opened_telemetry, told
from aican.entrypoints.transport import Told, carry, with_pauses
from aican.entrypoints.understanding.acknowledgement import Acknowledged, Opening, bridge_of, request_of
from aican.entrypoints.understanding.understanding import Scoring, opened_scores
from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Command,
    LimitReached,
    NotAnOrder,
    OnChannel,
    Order,
    Repertoire,
    ToolCommands,
    Unnamed,
    Unrunnable,
)
from aican.features.control.abilities.recognize_orders.domain.standards import standard_intent
from aican.features.control.abilities.recognize_orders.implementation.follow_hushes import follow_hushes
from aican.features.control.abilities.recognize_orders.implementation.recognize_orders import DirectOrders
from aican.features.control.abilities.take_orders.domain.orders import Terms
from aican.features.control.abilities.take_orders.implementation.take_orders import TakenOrders
from aican.features.control.domain.ports import Done, Failed
from aican.features.conversation.abilities.hold_conversation.domain.assistant import (
    AgentMessageChunk,
    ClipStopRequested,
)
from aican.features.conversation.abilities.hold_conversation.domain.news import NewsWording
from aican.features.conversation.abilities.hold_conversation.implementation.hold_conversation import (
    Mouth,
    hold_conversation,
)
from aican.features.conversation.domain.turn_taking import (
    Asked,
    ClipStopAsked,
    ConversationEnded,
    Event,
    OrderDone,
    Ordering,
    PlaybackPaused,
    PlaybackResumed,
    Rebuilt,
    Reconfigured,
    SoundDismissed,
    SpeechEnded,
    SpeechStarted,
    Transcribed,
    VoiceDetected,
    VoiceLoading,
    VoiceReady,
)
from aican.features.conversation.domain.turn_trace import AudioStalled, Understood
from aican.features.hearing.abilities.listen.domain.heard import (
    Heard,
    Speaking,
    Turn,
    TurnChecked,
    Utterance,
    VoiceStarted,
)
from aican.features.hearing.abilities.listen.domain.voicing import Voicing
from aican.features.hearing.abilities.listen.implementation.listen import Ears, Tuning, listen
from aican.features.hearing.abilities.transcribe.domain.rescue import Begun, Dropped, Ended, Rescue, Said, Unheard
from aican.features.hearing.abilities.transcribe.implementation.text_filters import HallucinationFilter
from aican.features.hearing.abilities.transcribe.implementation.transcribe import (
    Rescuing,
    Transcription,
    transcribe_utterances,
)
from aican.features.hearing.domain.approval import approves
from aican.features.hearing.domain.noise import Hallucinations
from aican.features.hearing.domain.utterance import Dismissed, UtteranceRules
from aican.features.speaking.abilities.acknowledge.domain.kinds import fallback
from aican.features.speaking.abilities.announce.domain.confirmations import Confirmation, Confirmations
from aican.features.speaking.abilities.announce.domain.wording import Wording
from aican.features.speaking.abilities.announce.implementation.announce import Announcements
from aican.features.speaking.abilities.mix.domain.channels import Kind, Pausing, Treatment, channels
from aican.features.speaking.abilities.mix.domain.ducking import DuckingRules
from aican.features.speaking.abilities.mix.domain.levels import FIXED, Direction, Trim
from aican.features.speaking.abilities.mix.domain.mixing import Mix, empty_mix
from aican.features.speaking.abilities.mix.implementation.player import Outlet, Player
from aican.features.speaking.abilities.play_clip.implementation.clip_file import ClipStream
from aican.features.speaking.abilities.relay_tools.implementation.relay_tools import relay_tools
from aican.features.speaking.domain.text import sentences_of
from aican.features.understanding.abilities.understand.implementation.understand import Understanding, follow
from aican.features.understanding.domain.meaning import Route
from aican.features.understanding.domain.text_stages import TextStage, through

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterable, Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_acknowledgement.ports import Acknowledgement
    from aican_audio_source.ports import AudioSource
    from aican_encoder.ports import Scores
    from aican_grammar.ports import Recognizer
    from aican_kernel.bus import Bus
    from aican_speech.ports import Synthesis
    from aican_telemetry_sink.ports import Telemetry as Sink
    from aican_tool_call.ports import ToolCalls
    from aican_tool_sound.entries import Entry
    from aican_tool_sound.ports import ToolSound
    from aican_transcriber.ports import Transcriber
    from aican_transport.ports import Transport
    from aican_turn_detector.ports import TurnDetector
    from aican_voice_detector.ports import VoiceDetector
    from anyio.abc import ObjectReceiveStream, ObjectSendStream, TaskGroup, TaskStatus
    from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import (
        AdaptedSection,
        ChannelSettings,
        ChannelsSettings,
        DuckingSettings,
        Settings,
        ToolSoundSettings,
        VoiceChannelSettings,
    )
    from aican.entrypoints.recording import Taps
    from aican.features.control.abilities.watch_tools.implementation.tool_watch import ToolWatch
    from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt, SessionUpdate
    from aican.features.conversation.abilities.hold_conversation.domain.ports import (
        Assistant,
        Interpreter,
        Telemetry,
    )
    from aican.features.conversation.abilities.hold_conversation.implementation.work_board import WorkBoard
    from aican.features.conversation.domain.turn_trace import Report
    from aican.features.speaking.abilities.hold_music.implementation.hold_music import HoldMusic
    from aican.features.speaking.abilities.mix.domain.channels import Channel
    from aican.features.speaking.abilities.mix.domain.played import Pause, Played
    from aican.features.speaking.abilities.mix.domain.ports import Hushes, Pauses, Reference
    from aican.features.understanding.abilities.understand.domain.ports import Flag

logger = logging.getLogger(__name__)


PATIENCE: Final = 0.05
VOICE: Final = "voice"
HOLD_MUSIC: Final = "hold_music"
STARTUP_MUSIC: Final = "startup_music"
CLIPS: Final = "clips"
ACKNOWLEDGEMENT: Final = "acknowledgement"
REBUILT_IN_THE_MOUTH: Final = frozenset({VOICE, HOLD_MUSIC, CLIPS})


def _log_hearing(each: TurnChecked, silence: float) -> None:
    match each:
        case TurnChecked(probability=probability, pause=pause, finished=True):
            logger.info(
                "turn finished (p=%.2f) after %.2f s of silence, %.2f s sooner than the silence rule",
                probability,
                pause,
                silence - pause,
            )
        case TurnChecked(probability=probability, pause=pause):
            logger.info("turn not finished (p=%.2f) after %.2f s of silence", probability, pause)
        case _:
            assert_never(each)


def _voicing(settings: Settings, detector: VoiceDetector) -> Voicing:
    return Voicing(volume_threshold=settings.voice_activity.volume_threshold, probability=detector.threshold)


def _rules(settings: Settings, turn: TurnDetector) -> UtteranceRules:
    voice_activity = settings.voice_activity
    return UtteranceRules(
        silence=settings.end_of_turn.silence,
        longest=voice_activity.longest,
        shortest_voice=voice_activity.shortest_voice,
        preroll=voice_activity.preroll,
        barge_in=voice_activity.barge_in,
        barge_window=voice_activity.barge_window,
        voice_lag=voice_activity.voice_lag,
        short_pause=turn.short_pause,
        unfinished_silence=turn.unfinished_silence,
    )


def _threshold(turn: TurnDetector) -> float:
    return math.inf if turn.threshold is None else turn.threshold


@dataclass(frozen=True, slots=True, kw_only=True)
class _Ports:
    detector: Switched[VoiceDetector]
    turn: Switched[TurnDetector]
    recognizer: Switched[Transcriber]

    def attributes(self) -> Mapping[str, str | float | bool]:
        return {**self.turn.current.attributes, **self.recognizer.current.attributes}


async def _entered_ports(adapters: AsyncExitStack, settings: Settings, bus: Bus) -> _Ports:
    return _Ports(
        detector=await adapters.enter_async_context(
            switched(opened_voice_detector(settings.voice_activity, bus.publish), _draining(settings, "voice_activity"))
        ),
        turn=await adapters.enter_async_context(
            switched(opened_turn_detector(settings.end_of_turn, bus.publish), _draining(settings, "end_of_turn"))
        ),
        recognizer=await adapters.enter_async_context(
            switched(
                opened_transcriber(settings.speech_recognition, bus.publish), _draining(settings, "speech_recognition")
            )
        ),
    )


def _ears(settings: Settings, rate: int, ports: _Ports) -> Ears:
    return Ears(
        detector=Detecting(switch=ports.detector, rate=rate),
        voicing=_voicing(settings, ports.detector.current),
        rules=_rules(settings, ports.turn.current),
        rate=rate,
        turn=Turn(judge=Judging(switch=ports.turn, rate=rate), threshold=_threshold(ports.turn.current)),
    )


def _tuning(settings: Settings, ports: _Ports) -> Tuning:
    return Tuning(
        voicing=_voicing(settings, ports.detector.current),
        rules=_rules(settings, ports.turn.current),
        turn_threshold=_threshold(ports.turn.current),
    )


type _Reply = Order | Unrunnable | Unnamed | OnChannel


def _text_stages(language: LanguagePack, orders: DirectOrders) -> tuple[TextStage[_Reply], ...]:
    hallucinations = Hallucinations(texts=language.hallucinations, prefixes=language.hallucination_prefixes)
    return (HallucinationFilter(hallucinations), orders)


async def _route(
    each: Heard,
    events: ObjectSendStream[Event],
    utterances: ObjectSendStream[bytes | Dismissed],
    silence: float,
    player: Player,
) -> None:
    match each:
        case VoiceStarted(at=at):
            player.hear(talking=True)
            await events.send(SpeechStarted(at=at))
        case Speaking(at=at):
            await events.send(VoiceDetected(at=at))
        case Utterance(pcm=pcm, ended=ended, turn_probability=probability):
            player.hear(talking=False)
            await events.send(SpeechEnded(at=ended, turn_probability=probability))
            await utterances.send(pcm)
        case Dismissed():
            player.hear(talking=False)
            await utterances.send(each)
        case TurnChecked():
            _log_hearing(each, silence)
        case _:
            assert_never(each)


def _samples(seconds: float, rate: int) -> int:
    return max(1, round(seconds * rate))


def _ducking(settings: DuckingSettings, rate: int) -> DuckingRules:
    return DuckingRules(
        lowered=settings.lowered,
        drop=_samples(settings.drop, rate),
        fade=_samples(settings.fade, rate),
        quiet=round(settings.quiet * rate),
        rise=_samples(settings.rise, rate),
    )


def _held(settings: ToolSoundSettings, rate: int) -> int:
    return _samples(settings.held, rate) * SAMPLE_BYTES


PAUSINGS: Final[Mapping[str, Pausing]] = {
    "passes": Pausing.PASSES,
    "waits": Pausing.WAITS,
    "goes_on_unheard": Pausing.GOES_ON_UNHEARD,
}


def _treatment(settings: ChannelSettings) -> Treatment:
    return Treatment(gain=settings.gain, pausing=PAUSINGS[settings.during_pause], trim=FIXED)


def _voice(settings: VoiceChannelSettings) -> Treatment:
    trim = Trim(step=settings.step, ceiling=settings.ceiling, floor=settings.floor)
    return Treatment(gain=settings.gain, pausing=PAUSINGS[settings.during_pause], trim=trim)


def _channels(settings: ChannelsSettings) -> Mapping[Kind, Channel]:
    return channels(
        {
            Kind.VOICE: _voice(settings.voice),
            Kind.ALARM: _treatment(settings.alarm),
            Kind.NOTIFICATION: _treatment(settings.notification),
            Kind.CLIP: _treatment(settings.clip),
            Kind.PROGRAMS: _treatment(settings.programs),
            Kind.HOLD_MUSIC: _treatment(settings.hold_music),
        }
    )


def _mix(settings: Settings, rate: int) -> Mix:
    return empty_mix(
        channels=_channels(settings.channels),
        ducking=_ducking(settings.ducking, rate),
        held=_held(settings.tool_sound, rate),
    )


def _routes(settings: Settings, language: LanguagePack) -> tuple[Route, ...]:
    return tuple(
        Route(
            name=route.name,
            threshold=settings.understanding.threshold if route.threshold is None else route.threshold,
            stops=route.stops,
            answers=route.answers,
        )
        for route in language.acknowledgements
    )


def _examples(language: LanguagePack) -> tuple[tuple[str, ...], ...]:
    return tuple(tuple(route.examples) for route in language.acknowledgements)


def _scores_opened(settings: Settings, language: LanguagePack, bus: Bus) -> AbstractAsyncContextManager[Scores]:
    return opened_scores(settings.understanding, _examples(language), bus.publish)


async def _entered_understanding(
    adapters: AsyncExitStack, settings: Settings, language: LanguagePack, bus: Bus
) -> tuple[Switched[Scores], Understanding]:
    scores = await adapters.enter_async_context(
        switched(_scores_opened(settings, language, bus), _draining(settings, "understanding"))
    )
    examples = _examples(language)
    logger.info("%d routes understood from %d examples", len(examples), sum(len(each) for each in examples))
    return scores, Understanding(scores=Scoring(switch=scores), routes=_routes(settings, language))


def _interpreting(understanding: Understanding) -> Interpreter:
    def interpret(words: str) -> Understood:
        meaning = understanding(words)
        if meaning.route is None:
            return Understood(route=None, ranking=meaning.ranking, fallback=fallback(words))
        return Understood(route=understanding.routes[meaning.route].name, ranking=meaning.ranking, fallback=None)

    return interpret


def _wording(language: LanguagePack) -> Wording:
    announcements = language.announcements
    return Wording(
        at_work=announcements.at_work,
        many_at_work=announcements.many_at_work,
        voice_lost=language.voice_lost,
        voice_starting=language.voice_starting,
        confirmations=Confirmations(
            general=language.confirmations.general,
            by_order={
                order: Confirmation(sentence=each.sentence, on_channel=each.on_channel, at_limit=each.at_limit)
                for order, each in language.confirmations.orders.items()
            },
        ),
    )


def _news(language: LanguagePack) -> NewsWording:
    wording = language.local_control
    return NewsWording(
        cut_while_talking=wording.cut_while_talking,
        cut_while_silent=wording.cut_while_silent,
        notification_said=wording.notification_said,
        notification_missed=wording.notification_missed,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _FollowingStops:
    assistant: Assistant
    understanding: Understanding
    flag: Flag

    async def prompt(self, prompt: Prompt) -> None:
        follow(self.flag, self.understanding(prompt.text))
        await self.assistant.prompt(prompt)

    async def tell(self, text: str) -> None:
        await self.assistant.tell(text)

    async def cancel(self) -> None:
        await self.assistant.cancel()

    async def close(self) -> None:
        await self.assistant.close()


def _stalls_told(telemetry: Telemetry) -> Callable[[float], None]:
    def stalled(waited: float) -> None:
        telemetry(AudioStalled(waited=waited))

    return stalled


@dataclass(frozen=True, slots=True, kw_only=True)
class _Reporting:
    switch: Switched[Sink]

    def __call__(self, report: Report, /) -> None:
        self.switch.current(told(report))


@dataclass(frozen=True, slots=True, kw_only=True)
class _Recorded:
    switch: Switched[Taps]

    def heard(self, frames: Callable[[Frame], Awaitable[None]]) -> Callable[[Frame], Awaitable[None]]:
        async def tapped(frame: Frame) -> None:
            self.switch.current.heard(frame)
            await frames(frame)

        return tapped

    def played(self, played: Played, /) -> None:
        self.switch.current.played(played)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Told:
    hearing: Mapping[str, str | float | bool]
    speech: Mapping[str, str]
    assistant: Mapping[str, str]


def _run_attributes(settings: Settings, said: _Told) -> Mapping[str, str | float | bool]:
    return run_attributes(settings, hearing=said.hearing, speech=said.speech, assistant=said.assistant)


def _telemetry_opened(settings: Settings, said: _Told, bus: Bus) -> AbstractAsyncContextManager[Sink]:
    return opened_telemetry(settings.telemetry, _run_attributes(settings, said), bus.publish)


@dataclass(frozen=True, slots=True, kw_only=True)
class AssistantSide:
    assistant: Assistant
    updates: ObjectReceiveStream[SessionUpdate]
    board: WorkBoard
    tool_refusal: Flag
    unanswered_after: float
    attributes: Mapping[str, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Local:
    repertoire: Repertoire
    control: Switched[None]
    watch: Switched[ToolWatch | None]
    grammar: Switched[Recognizer]
    calls: Switched[ToolCalls]
    orders: TakenOrders


@dataclass(frozen=True, slots=True, kw_only=True)
class _BeforeTheAgent:
    ports: _Ports
    stages: tuple[TextStage[_Reply], ...]
    orders: DirectOrders
    understanding: Understanding
    scores: Switched[Scores]
    acknowledging: Switched[Acknowledgement]
    route_of: Callable[[str], str | None]


@dataclass(slots=True, kw_only=True)
class _AfterTheAgent:
    voices: Voices
    revoicing: Revoicing
    announcements: Announcements
    recordings: EffectedRecordings


@dataclass(frozen=True, slots=True, kw_only=True)
class _AudioOut:
    player: Player
    hold_music: Switched[HoldMusic | None]
    startup_music: HoldMusic | None
    effects: ChannelEffects
    tool_sound: ToolSound | None
    entries: tuple[Entry, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Pipeline:
    transport: Transport
    called: Callable[[], None]
    audio_in: Processing
    before_the_agent: _BeforeTheAgent
    agent: AssistantSide
    after_the_agent: _AfterTheAgent
    audio_out: _AudioOut
    superseded: Retirements


@dataclass(frozen=True, slots=True, kw_only=True)
class _SideChannels:
    bus: Bus
    telemetry: _Reporting
    recording: _Recorded
    local: _Local
    voice_watch: Watch


def _heard_through(
    pipeline: _Pipeline, recording: _Recorded, frames: Callable[[Frame], Awaitable[None]]
) -> Callable[[Frame], Awaitable[None]]:
    return recording.heard(pipeline.audio_in.heard(frames))


def _reference_loop(audio_in: Processing, recording: _Recorded) -> Reference:
    return audio_in.played(recording.played)


def _draining(settings: Settings, port: str) -> Draining:
    return Draining(port=port, after=settings.drain_after)


def _mouth_of(base: Mouth, pipeline: _Pipeline) -> Mouth:
    before, after, superseded = pipeline.before_the_agent, pipeline.after_the_agent, pipeline.superseded
    retiring = superseded.due()
    engine, hold_music = superseded.held(after.revoicing.voice), superseded.held(pipeline.audio_out.hold_music)
    spoken = after.announcements.spoken_in(engine.fingerprint)
    return replace(
        base,
        voice=partial(voice_streamed, engine),
        recordings=after.recordings,
        acknowledgement=Acknowledged(switch=before.acknowledging, route_of=before.route_of, voice=engine.fingerprint),
        announcement=spoken,
        voice_lost=spoken.voice_lost,
        order_done=spoken.order_done,
        voice_starting=spoken.voice_starting,
        hold_music=hold_music,
        notification_voice=partial(voice_of, engine),
        retiring=retiring,
    )


@dataclass(slots=True, kw_only=True)
class _Running:
    settings: Settings
    told: _Told
    unanswered_after: float
    voice_ready: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class _Kit:
    pipeline: _Pipeline
    sides: _SideChannels
    language: LanguagePack


@dataclass(frozen=True, slots=True, kw_only=True)
class _Tunable:
    kit: _Kit
    running: _Running
    tunings: ObjectSendStream[Tuning]
    events: ObjectSendStream[Event]
    base: Mouth
    rebuilds: ObjectSendStream[Mouth]
    tasks: TaskGroup


async def _send_rebuilt(tunable: _Tunable, brick: str) -> None:
    await tunable.kit.sides.bus.publish(Ready(brick=brick))


async def _rebuilt_into_the_mouth(readies: AsyncIterable[Ready], tunable: _Tunable) -> None:
    async for ready in readies:
        if ready.brick == SPEECH_SYNTHESIS:
            _ = tunable.tasks.start_soon(tunable.kit.pipeline.after_the_agent.voices.refresh)
        if ready.brick in REBUILT_IN_THE_MOUTH:
            await tunable.rebuilds.send(_mouth_of(tunable.base, tunable.kit.pipeline))
            await tunable.events.send(Rebuilt())


def _hold_music_opening(
    settings: Settings, speaker: Outlet, effects: ChannelEffects, bus: Bus
) -> AbstractAsyncContextManager[HoldMusic | None]:
    context = Context(brick=HOLD_MUSIC, clock=anyio.current_time, publish=bus.publish)
    started = partial(effects.started, HOLD_MUSIC)
    opening = music_opened(settings.hold_music, settings.hold_music, speaker, started, context)
    return published(HOLD_MUSIC, opening, bus.publish)


def _startup_music_opening(
    settings: Settings, speaker: Outlet, effects: ChannelEffects, bus: Bus
) -> AbstractAsyncContextManager[HoldMusic | None]:
    context = Context(brick=STARTUP_MUSIC, clock=anyio.current_time, publish=bus.publish)
    started = partial(effects.started, STARTUP_MUSIC)
    opening = music_opened(settings.hold_music.startup, settings.hold_music, speaker, started, context)
    return published(STARTUP_MUSIC, opening, bus.publish)


async def _rebuild_hold_music(tunable: _Tunable, running: Settings, settings: Settings) -> None:
    if not hold_music_changed(running, settings):
        return
    audio_out = tunable.kit.pipeline.audio_out
    speaker = audio_out.player.output(Kind.HOLD_MUSIC)
    await audio_out.hold_music.switch(_hold_music_opening(settings, speaker, audio_out.effects, tunable.kit.sides.bus))
    logger.info("hold music rebuilt: %s", settings.hold_music.adapter)


async def _rebuild_telemetry(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    pipeline, sides = tunable.kit.pipeline, tunable.kit.sides
    said = _Told(
        hearing=pipeline.before_the_agent.ports.attributes(),
        speech=pipeline.after_the_agent.voices.target.attributes,
        assistant=tunable.running.told.assistant,
    )
    before = (running.telemetry, _run_attributes(running, tunable.running.told))
    tunable.running.told = said
    if before == (settings.telemetry, _run_attributes(settings, said)):
        return settings
    try:
        await sides.telemetry.switch.switch(_telemetry_opened(settings, said, sides.bus))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the telemetry is kept, the new one could not start: %s", error)
        return kept(settings, running, "telemetry")
    return settings


async def _rebuild_recording(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    if running.recording == settings.recording:
        return settings
    sides = tunable.kit.sides
    try:
        await sides.recording.switch.switch(opened_recording(settings.recording, sides.bus.publish))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the recording is kept, the new one could not start: %s", error)
        return kept(settings, running, RECORDING)
    logger.info("recording rebuilt: %s", settings.recording.adapter)
    return settings


async def _rebuild_voice(tunable: _Tunable, running: Settings, settings: Settings) -> tuple[Settings, bool]:
    if not voice_changed(running, settings):
        return settings, False
    revoicing = tunable.kit.pipeline.after_the_agent.revoicing
    opening = partial(opened_speech, settings, tunable.kit.language)
    match await revoicing.tried(opening, tunable.kit.sides.bus.publish, tunable.tasks):
        case Refusal(reason=reason):
            logger.warning("the voice is kept, the new one cannot speak: %s", reason)
            return kept_voice(settings, running=running), False
        case swapped:
            return settings, swapped


@dataclass(frozen=True, slots=True, kw_only=True)
class _Opened:
    language: LanguagePack
    voices: Voices
    telemetry: _Reporting


def _route_of(understanding: Understanding) -> Callable[[str], str | None]:
    def route_of(words: str) -> str | None:
        route = understanding(words).route
        return None if route is None else understanding.routes[route].name

    return route_of


def _acknowledgement_opened(settings: Settings, kit: _Opened, bus: Bus) -> AbstractAsyncContextManager[Acknowledgement]:
    opening = Opening(
        settings=settings.acknowledgement,
        language=kit.language,
        bridge=bridge_of(kit.voices, kit.language, kit.telemetry),
        context=Context(brick=ACKNOWLEDGEMENT, clock=anyio.current_time, publish=bus.publish),
    )
    return published(ACKNOWLEDGEMENT, opening.opened(), bus.publish)


async def _rebuild_acknowledgement(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    if running.acknowledgement == settings.acknowledgement:
        return settings
    kit = tunable.kit
    opened = _Opened(language=kit.language, voices=kit.pipeline.after_the_agent.voices, telemetry=kit.sides.telemetry)
    try:
        await kit.pipeline.before_the_agent.acknowledging.switch(
            _acknowledgement_opened(settings, opened, kit.sides.bus)
        )
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the acknowledgement is kept, the new one could not start: %s", error)
        return kept(settings, running, "acknowledgement")
    return settings


def _tables_changed(before: AdaptedSection, after: AdaptedSection) -> bool:
    return (before.adapter, before.tables()) != (after.adapter, after.tables())


async def _rebuild_voice_detector(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    if not _tables_changed(running.voice_activity, settings.voice_activity):
        return settings
    ports, publish = tunable.kit.pipeline.before_the_agent.ports, tunable.kit.sides.bus.publish
    try:
        await ports.detector.switch(opened_voice_detector(settings.voice_activity, publish))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the voice detector is kept, the new one could not start: %s", error)
        return kept(settings, running, "voice_activity")
    logger.info("voice detector rebuilt: %s", settings.voice_activity.adapter)
    return settings


async def _rebuild_turn_detector(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    ports, publish = tunable.kit.pipeline.before_the_agent.ports, tunable.kit.sides.bus.publish
    if not _tables_changed(running.end_of_turn, settings.end_of_turn):
        refusal = refusal_of(ports.turn.current, settings.end_of_turn.silence)
        if refusal is None:
            return settings
        logger.warning("the end of turn is kept: %s", refusal)
        return kept(settings, running, "end_of_turn")
    try:
        await ports.turn.switch(opened_turn_detector(settings.end_of_turn, publish))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the turn detector is kept, the new one could not start: %s", error)
        return kept(settings, running, "end_of_turn")
    logger.info("turn detector rebuilt: %s", settings.end_of_turn.adapter)
    return settings


async def _rebuild_transcriber(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    if not _tables_changed(running.speech_recognition, settings.speech_recognition):
        return settings
    ports, publish = tunable.kit.pipeline.before_the_agent.ports, tunable.kit.sides.bus.publish
    try:
        await ports.recognizer.switch(opened_transcriber(settings.speech_recognition, publish))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the speech recognizer is kept, the new one could not start: %s", error)
        return kept(settings, running, "speech_recognition")
    logger.info("speech recognizer rebuilt: %s", settings.speech_recognition.adapter)
    return settings


async def _rebuild_understanding(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    if not _tables_changed(running.understanding, settings.understanding):
        return settings
    scores, bus = tunable.kit.pipeline.before_the_agent.scores, tunable.kit.sides.bus
    try:
        await scores.switch(_scores_opened(settings, tunable.kit.language, bus))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the encoder is kept, the new one could not start: %s", error)
        return kept(settings, running, "understanding")
    logger.info("encoder rebuilt: %s", settings.understanding.adapter)
    return settings


async def _rebuild_hearing(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    voiced = await _rebuild_voice_detector(tunable, running, settings)
    judged = await _rebuild_turn_detector(tunable, running, voiced)
    transcribed = await _rebuild_transcriber(tunable, running, judged)
    return await _rebuild_understanding(tunable, running, transcribed)


def _chosen(section: AdaptedSection) -> tuple[str, object]:
    return section.adapter, section_of(section)


async def _rebuild_local(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    local, bus = tunable.kit.sides.local, tunable.kit.sides.bus
    taken = settings
    if _chosen(running.local_control) != _chosen(taken.local_control) and not await _open_local_control(
        local, taken, bus
    ):
        taken = kept(taken, running, "local_control")
    if _chosen(running.tool_watch) != _chosen(taken.tool_watch) and not await _open_tool_watch(local, taken, bus):
        taken = kept(taken, running, "tool_watch")
    if _chosen(running.grammar) != _chosen(taken.grammar) and not await _open_grammar(
        local, taken, tunable.kit.language, bus
    ):
        taken = kept(taken, running, "grammar")
    if _chosen(running.tool_calls) != _chosen(taken.tool_calls) and not await switched_to(
        local.calls, _tool_calls_opened(taken, bus), "the tool calls are kept"
    ):
        taken = kept(taken, running, "tool_calls")
    return taken


async def _rebuild_input(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    pipeline, publish = tunable.kit.pipeline, tunable.kit.sides.bus.publish
    if not await pipeline.audio_in.reload(running.input_processing, settings.input_processing, publish):
        settings = kept(settings, running, "input_processing")
    return settings


async def _rebuild(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    heard = await _rebuild_input(
        tunable, running, await _rebuild_local(tunable, running, await _rebuild_hearing(tunable, running, settings))
    )
    if not await tunable.kit.pipeline.audio_out.effects.reload(running.channels, heard.channels):
        heard = kept(heard, running, "channels")
    await _rebuild_hold_music(tunable, running, heard)
    taken, swapped = await _rebuild_voice(tunable, running, heard)
    taken = await _rebuild_telemetry(tunable, running, taken)
    taken = await _rebuild_recording(tunable, running, taken)
    taken = await _rebuild_acknowledgement(tunable, running, taken)
    if swapped:
        await _send_rebuilt(tunable, VOICE)
    if hold_music_changed(running, taken):
        await _send_rebuilt(tunable, HOLD_MUSIC)
    if running.clips != taken.clips:
        await _send_rebuilt(tunable, CLIPS)
    return taken


async def _retune(tunable: _Tunable, settings: Settings) -> Settings:
    running = tunable.running.settings
    taken = await _rebuild(tunable, running, settings)
    tunable.running.settings = taken
    if taken.assistant != running.assistant:
        tunable.running.unanswered_after = await unanswered_after_of(taken.assistant, tunable.kit.sides.bus.publish)
    pipeline = tunable.kit.pipeline
    pipeline.audio_out.player.retune(
        channels=_channels(taken.channels), ducking=_ducking(taken.ducking, RATE), held=_held(taken.tool_sound, RATE)
    )
    if taken.master != running.master:
        pipeline.audio_out.player.master = limiter(ceiling=taken.master.ceiling, rate=RATE)
    pipeline.before_the_agent.understanding.reroute(_routes(taken, tunable.kit.language))
    await tunable.tunings.send(_tuning(taken, pipeline.before_the_agent.ports))
    await tunable.events.send(
        Reconfigured(
            end_of_turn=end_of_turn_of(taken.end_of_turn),
            hold_music_delay=taken.hold_music.delay,
            unanswered_after=tunable.running.unanswered_after,
        )
    )
    logger.info(
        "reloaded settings handed to the input processing, listening, transcription, the mix, the voice and turn taking"
    )
    return taken


async def _relay_updates(side: AssistantSide, events: ObjectSendStream[Event]) -> None:
    async for update in side.updates:
        match update:
            case AgentMessageChunk(text=text, recording=recording, closing=closing):
                recordings = () if recording is None else (recording,)
                await events.send(Asked(sentences=(*sentences_of(text), *recordings), ending=closing))
            case ClipStopRequested():
                await events.send(ClipStopAsked(at=anyio.current_time()))
            case _:
                for event in side.board.events_of(update, anyio.current_time()):
                    await events.send(event)


async def _started(tunable: _Tunable) -> None:
    kit, running = tunable.kit, tunable.running
    greeting = secrets.choice(kit.language.greetings)
    kit.pipeline.before_the_agent.acknowledging.current.said(greeting)
    watch = kit.sides.voice_watch
    if not await watch.settled():
        logger.info("the speech server is loading: what is heard is dropped until it is ready")
        await tunable.events.send(VoiceLoading())
    await watch.until_ready()
    running.voice_ready = True
    logger.info("the speech server is ready: what is heard is taken from now on")
    await tunable.events.send(VoiceReady(sentences=sentences_of(kit.language.voice_ready)))
    notice = waiting_notice(running.settings.command_sheets, declared_tools(running.settings), kit.language)
    if notice:
        logger.info("told when greeting: %s", notice)
    await tunable.events.send(Asked(sentences=(*sentences_of(greeting), *sentences_of(notice)), ending=False))
    voices = kit.pipeline.after_the_agent.voices
    if not voices.ready:
        voices.ready = True
        _ = tunable.tasks.start_soon(kit.pipeline.after_the_agent.revoicing.taken)


async def _ended(tunable: _Tunable) -> None:
    tunable.running.voice_ready = False
    await tunable.events.send(ConversationEnded())


@dataclass(frozen=True, slots=True, kw_only=True)
class Conversing:
    retune: Callable[[Settings], Awaitable[Settings]]
    started: Callable[[], Awaitable[None]]
    ended: Callable[[], Awaitable[None]]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Hearing:
    events: ObjectSendStream[Event]
    utterances: ObjectSendStream[bytes | Dismissed]
    running: _Running
    player: Player
    before: _BeforeTheAgent
    language: LanguagePack
    voices: Voices

    async def heard(self, each: Heard) -> None:
        await _route(each, self.events, self.utterances, self.running.settings.end_of_turn.silence, self.player)

    def stops(self, text: str, /) -> bool:
        match through(self.before.stages, text):
            case None:
                return False
            case str() as words:
                return self.before.understanding(words).stops
            case _:
                return self.before.understanding(text).stops

    async def told(self, rescue: Rescue, /) -> None:
        match rescue:
            case Begun(at=at):
                await self.events.send(SpeechStarted(at=at))
            case Ended(at=at):
                await self.events.send(SpeechEnded(at=at, turn_probability=None))
            case Said(text=text):
                logger.info("kept a dismissed sound, since it asks to stop: %r", text)
                await self.transcribed(text)
            case Dropped(voice=voice, duration=lasted):
                logger.info("dismissed a sound of %.2f s holding %.2f s of voice", lasted, voice)
                await self.events.send(SoundDismissed())
            case Unheard(duration=lasted):
                logger.info("dismissed a loud sound of %.2f s holding no voice", lasted)
            case _:
                assert_never(rescue)

    async def transcribed(self, text: str, /) -> None:
        match through(self.before.stages, text):
            case None:
                await self._send(text, noise=True, ordered=None)
            case str() as words:
                await self._send(words, noise=False, ordered=None)
            case reply:
                await self._send(text, noise=False, ordered=_ordering(reply))

    async def _send(self, text: str, *, noise: bool, ordered: Ordering | None) -> None:
        meaning = None if noise else self.before.understanding(text)
        stops = meaning is not None and meaning.stops
        answered = meaning is not None and meaning.answers
        approving = not noise and approves(text, self.language.approvals)
        if not noise and ordered is None and self.running.voice_ready:
            request = request_of(text, self.before.route_of, self.voices.engine.fingerprint)
            self.before.acknowledging.current.anticipate(request)
        await self.events.send(
            Transcribed(
                ordered=ordered,
                text=text,
                at=anyio.current_time(),
                noise=noise,
                stops=stops,
                answered=answered,
                approving=approving,
            )
        )


def _ordering(reply: _Reply) -> Ordering:
    match reply:
        case Order() | Unrunnable() | OnChannel():
            return Ordering.NAMED
        case Unnamed():
            return Ordering.UNNAMED


def _repertoire(settings: Settings) -> Repertoire:
    adapter = tool_calls_of(settings.tool_calls)
    runnable = runnable_with(adapter, settings.tool_launch)
    tools = tuple(
        ToolCommands(
            alias=tool.alias,
            commands=tuple(
                Command(
                    name=each.name,
                    title=each.title,
                    action=each.action,
                    parameters=each.input_schema,
                    orderable=adapter.runs(each.action) and not adapter.answers(each.action),
                )
                for each in accepted_commands(settings.command_sheets, tool, runnable)
            ),
            auto=declared.auto,
        )
        for declared, tool in zip(settings.tools, declared_tools(settings), strict=True)
    )
    return Repertoire(tools=tools, standards=standards_of(adapter))


def _tool_calls_opened(settings: Settings, bus: Bus) -> AbstractAsyncContextManager[ToolCalls]:
    return opened_tool_calls(settings.tool_calls, bus.publish)


async def _entered_local(
    adapters: AsyncExitStack,
    events: MemoryObjectSendStream[Event],
    running: _Running,
    language: LanguagePack,
    bus: Bus,
) -> _Local:
    def terms() -> Mapping[str, Terms]:
        control = running.settings.local_control
        return {
            kind: Terms(
                expires_after=expires_after,
                uninterruptible_for=control.uninterruptible_for if kind in control.uninterruptible else 0.0,
            )
            for kind, expires_after in control.notifications.items()
        }

    local = _Local(
        repertoire=_repertoire(running.settings),
        control=await adapters.enter_async_context(
            switched(nullcontext(None), _draining(running.settings, "local_control"))
        ),
        watch=await adapters.enter_async_context(switched(_unwatched(), _draining(running.settings, "tool_watch"))),
        grammar=await adapters.enter_async_context(switched(no_grammar(), _draining(running.settings, "grammar"))),
        calls=await adapters.enter_async_context(
            switched(_tool_calls_opened(running.settings, bus), _draining(running.settings, "tool_calls"))
        ),
        orders=TakenOrders(bridge=AskedOfTheConversation(events=events), terms=terms),
    )
    _ = await _open_grammar(local, running.settings, language, bus)
    return local


def _unwatched() -> AbstractAsyncContextManager[ToolWatch | None]:
    return nullcontext(None)


async def _open_local_control(local: _Local, settings: Settings, bus: Bus) -> bool:
    opening = opened_local_control(settings.local_control, local.orders, bus.publish)
    return await switched_to(local.control, opening, "local control is off")


async def _open_tool_watch(local: _Local, settings: Settings, bus: Bus) -> bool:
    tools = watched_tools(settings.tool_watch, local.repertoire.tools)
    if not tools:
        return True
    opening = opened_tool_watch(settings.tool_watch, tools, bus.publish)
    return await switched_to(local.watch, opening, "watched tools: off")


async def _open_listeners(local: _Local, settings: Settings, bus: Bus) -> None:
    _ = await _open_local_control(local, settings, bus)
    _ = await _open_tool_watch(local, settings, bus)


async def _open_grammar(local: _Local, settings: Settings, language: LanguagePack, bus: Bus) -> bool:
    vocabulary = vocabulary_of(language.code, language.orders, language.channels, local.repertoire)
    if vocabulary is None:
        return True
    opening = opened_grammar(settings.grammar, vocabulary, bus.publish)
    return await switched_to(local.grammar, opening, "orders are heard by their titles only, the grammar is off")


@dataclass(slots=True, kw_only=True)
class _Levels:
    player: Player | None

    def __call__(self, channel: str, /, *, louder: bool) -> bool:
        if self.player is None:
            return False
        return self.player.trim(Kind[channel.upper()], Direction.LOUDER if louder else Direction.SOFTER)


def _report_sheets(tools: tuple[ToolCommands, ...], settings: Settings) -> None:
    declared = declared_tools(settings)
    accepted = {tool.alias for tool in accepted_tools(settings.command_sheets, declared)}
    logger.info("direct orders: %d tools with %d accepted commands", len(tools), sum(len(t.commands) for t in tools))
    for tool in tools:
        if tool.alias in accepted:
            logger.info("direct orders: %s serves %d commands", tool.alias, len(tool.commands))
    for stale in stale_sheets(settings.command_sheets, declared):
        logger.warning("%s", stale_sheet_warning(stale))


def _direct_orders(local: _Local, settings: Settings, levels: _Levels) -> DirectOrders:
    _report_sheets(local.repertoire.tools, settings)
    return DirectOrders(
        grammar=RecognizingOrders(switch=local.grammar),
        repertoire=local.repertoire,
        calls=Calling(local.calls),
        players=Players(switch=local.watch),
        channels=channel_aliases(settings.tools),
        levels=levels,
    )


def _on_channel(order: OnChannel, outcome: str | LimitReached | None) -> OrderDone | str:
    match outcome:
        case str():
            return outcome
        case LimitReached():
            return OrderDone(order=order.intent, channel=order.channel, at_limit=True)
        case None:
            return OrderDone(order=order.intent, channel=order.channel, at_limit=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class _RunningOrders:
    direct: DirectOrders

    async def run(self, words: str, /) -> OrderDone | str:
        match self.direct.recognize(words):
            case Order() as order:
                return await self._outcome(order)
            case Unrunnable(reason=reason):
                return reason
            case Unnamed() as unnamed:
                failure = await self.direct.run_unnamed(unnamed)
                return failure or OrderDone(order=unnamed.intent, channel=None, at_limit=False)
            case OnChannel() as on_channel:
                return _on_channel(on_channel, await self.direct.run_on_channel(on_channel))
            case NotAnOrder():
                return "the words are no longer an order the bridge recognises"

    async def _outcome(self, order: Order) -> OrderDone | str:
        match await self.direct.run_named(order):
            case Done():
                return OrderDone(
                    order=standard_intent(self.direct.repertoire.standards, order.command), channel=None, at_limit=False
                )
            case Failed(reason=reason):
                return reason


def _base_mouth(settings: Settings, kit: _Kit) -> Mouth:
    pipeline, language = kit.pipeline, kit.language
    before, after, audio_out, agent = (
        pipeline.before_the_agent,
        pipeline.after_the_agent,
        pipeline.audio_out,
        pipeline.agent,
    )
    retiring = pipeline.superseded.due()
    engine, hold_music = pipeline.superseded.held(after.revoicing.voice), pipeline.superseded.held(audio_out.hold_music)
    spoken = after.announcements.spoken_in(engine.fingerprint)
    return Mouth(
        voice=partial(voice_streamed, engine),
        recordings=after.recordings,
        speaker=audio_out.player.output(Kind.VOICE),
        clip_speaker=audio_out.player.output(Kind.CLIP),
        assistant=_FollowingStops(
            assistant=agent.assistant,
            understanding=before.understanding,
            flag=agent.tool_refusal,
        ),
        rate=RATE,
        clock=anyio.current_time,
        sleep=anyio.sleep,
        acknowledgement=Acknowledged(switch=before.acknowledging, route_of=before.route_of, voice=engine.fingerprint),
        understood=_interpreting(before.understanding),
        announcement=spoken,
        voice_lost=spoken.voice_lost,
        order_done=spoken.order_done,
        end_of_turn=end_of_turn_of(settings.end_of_turn),
        hold_music=hold_music,
        hold_music_delay=settings.hold_music.delay,
        unanswered=sentences_of(language.unanswered),
        unanswered_after=agent.unanswered_after,
        telemetry=kit.sides.telemetry,
        refuse_tools=agent.tool_refusal.hoist,
        news=_news(language),
        notification_voice=partial(voice_of, engine),
        orders=_RunningOrders(direct=before.orders),
        voice_ready=False,
        voice_starting=spoken.voice_starting,
        startup_music=audio_out.startup_music,
        retiring=retiring,
    )


def _told_hushes(hushes: MemoryObjectSendStream[frozenset[str]]) -> Hushes:
    def tell(hushed: frozenset[Kind], /) -> None:
        hushes.send_nowait(frozenset(kind.name.lower() for kind in hushed))

    return tell


def _told_pauses(events: MemoryObjectSendStream[Event]) -> Pauses:
    def tell(pause: Pause, /) -> None:
        events.send_nowait(PlaybackPaused(at=pause.at) if pause.paused else PlaybackResumed(at=pause.at))

    return tell


@dataclass(frozen=True, slots=True, kw_only=True)
class Wiring:
    transport: Transport
    called: Callable[[], None]
    bus: Bus
    clips: AudioSource


@dataclass(frozen=True, slots=True, kw_only=True)
class _Spoken:
    voices: Voices
    announcements: Announcements
    acknowledging: Switched[Acknowledgement]


async def _entered_speakers(adapters: AsyncExitStack, settings: Settings, opened: _Opened, bus: Bus) -> _Spoken:
    voices = opened.voices
    announcements = Announcements(wording=_wording(opened.language))
    await announcements.recall(voices.engine)
    _ = await adapters.enter_async_context(voices.following(announcements.prepare))
    acknowledging = await adapters.enter_async_context(
        switched(_acknowledgement_opened(settings, opened, bus), _draining(settings, "acknowledgement"))
    )
    return _Spoken(voices=voices, announcements=announcements, acknowledging=acknowledging)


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
    local: _Local
    orders: DirectOrders
    levels: _Levels
    recording: _Recorded
    tool_sound: ToolSound | None
    effects: ChannelEffects
    input_processing: Processing
    voice_watch: Watch
    voice: Switched[Synthesis]
    ports: _Ports
    telemetry: _Reporting
    spoken: _Spoken
    scores: Switched[Scores]
    understanding: Understanding


async def _entered(
    adapters: AsyncExitStack,
    language: LanguagePack,
    events: MemoryObjectSendStream[Event],
    running: _Running,
    bus: Bus,
) -> _Entered:
    settings = running.settings
    scores, understanding = await _entered_understanding(adapters, settings, language, bus)
    local = await _entered_local(adapters, events, running, language, bus)
    levels = _Levels(player=None)
    orders = _direct_orders(local, settings, levels)
    recording = _Recorded(
        switch=await adapters.enter_async_context(
            switched(opened_recording(settings.recording, bus.publish), _draining(settings, "recording"))
        )
    )
    tool_sound = await tool_sound_entered(adapters, settings.tool_sound, bus.publish)
    effects = await entered_effects(adapters, settings.channels, drain_after=settings.drain_after, publish=bus.publish)
    input_processing = Processing(
        await adapters.enter_async_context(
            switched(
                opened_input_processor(settings.input_processing, bus.publish), _draining(settings, "input_processing")
            )
        ),
        settings.input_processing,
        RATE,
    )
    voice_watch = await adapters.enter_async_context(watching(bus, SPEECH_SYNTHESIS))
    voice = await adapters.enter_async_context(
        switched(opened_speech(settings, language, bus.publish), _draining(settings, SPEECH_SYNTHESIS))
    )
    ports = await _entered_ports(adapters, settings, bus)
    running.told = _Told(hearing=ports.attributes(), speech=voice.current.attributes, assistant=running.told.assistant)
    telemetry = _Reporting(
        switch=await adapters.enter_async_context(
            switched(_telemetry_opened(settings, running.told, bus), _draining(settings, "telemetry"))
        )
    )
    spoken = await _entered_speakers(
        adapters, settings, _Opened(language=language, voices=Voices(voice.current), telemetry=telemetry), bus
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


def _before_the_agent(language: LanguagePack, entered: _Entered) -> _BeforeTheAgent:
    understanding = entered.understanding
    return _BeforeTheAgent(
        ports=entered.ports,
        stages=_text_stages(language, entered.orders),
        orders=entered.orders,
        understanding=understanding,
        scores=entered.scores,
        acknowledging=entered.spoken.acknowledging,
        route_of=_route_of(understanding),
    )


def _after_the_agent(entered: _Entered, clips: AudioSource, bus: Bus) -> _AfterTheAgent:
    voices = entered.spoken.voices
    return _AfterTheAgent(
        voices=voices,
        revoicing=Revoicing(voices, entered.voice, partial(bus.publish, Ready(brick=VOICE))),
        announcements=entered.spoken.announcements,
        recordings=EffectedRecordings(
            recordings=ClipStream(source=clips, rate=RATE), started=partial(entered.effects.started, CLIP)
        ),
    )


async def _entered_audio_out(
    adapters: AsyncExitStack, settings: Settings, player: Player, entered: _Entered, bus: Bus
) -> _AudioOut:
    music = player.output(Kind.HOLD_MUSIC)
    return _AudioOut(
        player=player,
        hold_music=await adapters.enter_async_context(
            switched(_hold_music_opening(settings, music, entered.effects, bus), _draining(settings, "hold_music"))
        ),
        startup_music=await adapters.enter_async_context(_startup_music_opening(settings, music, entered.effects, bus)),
        effects=entered.effects,
        tool_sound=entered.tool_sound,
        entries=entries(settings.tools),
    )


def _run(tunable: _Tunable, flows: _Flows, settings: Settings) -> None:
    pipeline, sides, language, tasks = tunable.kit.pipeline, tunable.kit.sides, tunable.kit.language, tunable.tasks
    before, audio_out = pipeline.before_the_agent, pipeline.audio_out
    hearing = _Hearing(
        events=flows.events_in,
        utterances=flows.utterances_in,
        running=tunable.running,
        player=audio_out.player,
        before=before,
        language=language,
        voices=pipeline.after_the_agent.voices,
    )
    told = Told(
        frames=_heard_through(pipeline, sides.recording, flows.frames_in.send),
        stalled=_stalls_told(sides.telemetry),
        called=pipeline.called,
    )
    _ = tasks.start_soon(carry, pipeline.transport, audio_out.player, told, settings.transport.listened)
    _ = tasks.start_soon(pipeline.audio_in.follow)
    _ = tasks.start_soon(
        listen,
        _ears(settings, RATE, before.ports),
        with_pauses(flows.frames_out, PATIENCE),
        hearing.heard,
        anyio.current_time,
        flows.tunings_out,
    )
    _ = tasks.start_soon(
        transcribe_utterances,
        Transcription(recognizer=Recognizing(switch=before.ports.recognizer), rate=RATE, language=language.code),
        flows.utterances_out,
        hearing.transcribed,
        Rescuing(stops=hearing.stops, tell=hearing.told),
    )
    _ = tasks.start_soon(hold_conversation, tunable.base, flows.events_out, flows.events_in.clone(), flows.rebuilds_out)
    _ = tasks.start_soon(_relay_updates, pipeline.agent, flows.events_in)


def _fed_into_the_mix(tasks: TaskGroup, audio_out: _AudioOut) -> None:
    if audio_out.tool_sound is not None:
        for entry in audio_out.entries:
            sound = EffectedSound(
                sound=EntrySound(sound=audio_out.tool_sound, entry=entry),
                started=partial(audio_out.effects.started, entry.value),
            )
            _ = tasks.start_soon(relay_tools, sound, audio_out.player.output(KINDS[entry]))


async def converse(
    settings: Settings,
    language: LanguagePack,
    side: AssistantSide,
    wiring: Wiring,
    *,
    task_status: TaskStatus[Conversing] = anyio.TASK_STATUS_IGNORED,
) -> None:
    bus = wiring.bus
    running = _Running(
        settings=settings,
        told=_Told(hearing={}, speech={}, assistant=side.attributes),
        unanswered_after=side.unanswered_after,
    )

    async with _flows() as flows, AsyncExitStack() as adapters:
        entered = await _entered(adapters, language, flows.events_in, running, bus)
        player = Player(
            clock=anyio.current_time,
            master=limiter(ceiling=settings.master.ceiling, rate=RATE),
            reference=_reference_loop(entered.input_processing, entered.recording),
            pauses=_told_pauses(flows.events_in),
            hushes=_told_hushes(flows.hushes_in),
            mix=_mix(settings, RATE),
        )
        entered.levels.player = player
        superseded = Retirements()
        pipeline = _Pipeline(
            transport=wiring.transport,
            called=wiring.called,
            audio_in=entered.input_processing,
            before_the_agent=_before_the_agent(language, entered),
            agent=side,
            after_the_agent=_after_the_agent(entered, wiring.clips, bus),
            audio_out=await _entered_audio_out(adapters, settings, player, entered, bus),
            superseded=superseded,
        )
        sides = _SideChannels(
            bus=bus,
            telemetry=entered.telemetry,
            recording=entered.recording,
            local=entered.local,
            voice_watch=entered.voice_watch,
        )
        kit = _Kit(pipeline=pipeline, sides=sides, language=language)
        readies = await adapters.enter_async_context(bus.subscribed(Ready))
        tasks = await adapters.enter_async_context(anyio.create_task_group())
        tunable = _Tunable(
            kit=kit,
            running=running,
            tunings=flows.tunings_in,
            events=flows.events_in,
            base=_base_mouth(settings, kit),
            rebuilds=flows.rebuilds_in,
            tasks=tasks,
        )

        _run(tunable, flows, settings)
        _fed_into_the_mix(tasks, pipeline.audio_out)
        _ = tasks.start_soon(follow_hushes, flows.hushes_out, entered.orders, channel_aliases(settings.tools))
        _ = tasks.start_soon(_rebuilt_into_the_mouth, readies, tunable)
        await _open_listeners(sides.local, settings, bus)
        task_status.started(
            Conversing(
                retune=partial(_retune, tunable),
                started=partial(_started, tunable),
                ended=partial(_ended, tunable),
            )
        )
