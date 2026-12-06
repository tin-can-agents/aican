import logging
import math
import os
import secrets
import time
from contextlib import AsyncExitStack, asynccontextmanager, nullcontext
from dataclasses import dataclass, replace
from functools import partial
from typing import TYPE_CHECKING, Final, assert_never

import anyio
from aican_audio.pcm import SAMPLE_BYTES
from aican_kernel.adapter import Context
from aican_kernel.events import Ready
from aican_speech.ports import SynthesisFailed
from aican_transport.audio import RATE
from aican_transport.received import Frame

from aican.configuration.log_config import kept_days
from aican.configuration.reload import hold_music_changed, kept, kept_voice, voice_changed
from aican.configuration.settings import (
    NoEchoFilterSettings,
    RapidfuzzEchoFilterSettings,
)
from aican.configuration.telemetry import exports_telemetry, run_attributes
from aican.entrypoints.acknowledgement import Acknowledged, PhrasingWiring, anticipate, phrasing
from aican.entrypoints.hearing import (
    Detecting,
    Judging,
    Recognizing,
    opened_transcriber,
    opened_turn_detector,
    opened_voice_detector,
    refusal_of,
)
from aican.entrypoints.hold_music import music_opened
from aican.entrypoints.input_processing import Processed, Unprocessed, chosen_input
from aican.entrypoints.lifecycle import Standby, Switched, Watch, published, switched, watching
from aican.entrypoints.recording import chosen_recording
from aican.entrypoints.speech import SPEECH_SYNTHESIS, opened_speech, voice_of, voice_streamed
from aican.entrypoints.telemetry import ChosenTelemetry, chosen_telemetry
from aican.entrypoints.tool_sound import entered as tool_sound_entered
from aican.entrypoints.tools import accepted_commands, declared_tools
from aican.entrypoints.transport import carry, with_pauses
from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Command,
    NotAnOrder,
    Order,
    ToolCommands,
    Unnamed,
    Unrunnable,
    names_of,
    standard_domains,
)
from aican.features.control.abilities.recognize_orders.implementation.hassil_grammar import hassil_grammar
from aican.features.control.abilities.recognize_orders.implementation.recognize_orders import DirectOrders
from aican.features.control.abilities.take_orders.implementation.session_bus import take_orders
from aican.features.control.abilities.watch_tools.domain.watch import watched_of
from aican.features.control.abilities.watch_tools.implementation.session_watch import ToolWatch, watch_tools
from aican.features.control.domain.ports import Done, Failed
from aican.features.control.implementation.session_bus import SessionBus
from aican.features.conversation.abilities.hold_conversation.domain.assistant import AgentMessageChunk
from aican.features.conversation.abilities.hold_conversation.domain.news import NewsWording
from aican.features.conversation.abilities.hold_conversation.implementation.hold_conversation import (
    Mouth,
    hold_conversation,
)
from aican.features.conversation.domain.turn_taking import (
    Asked,
    CutAsked,
    Event,
    NotificationAsked,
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
from aican.features.hearing.abilities.transcribe.domain.own_words import EchoRules
from aican.features.hearing.abilities.transcribe.implementation.rapidfuzz_likeness import RapidfuzzLikeness
from aican.features.hearing.abilities.transcribe.implementation.recent_sayings import RecentSayings
from aican.features.hearing.abilities.transcribe.implementation.text_filters import (
    HallucinationFilter,
    OwnWordsFilter,
)
from aican.features.hearing.abilities.transcribe.implementation.transcribe import (
    Transcription,
    transcribe_utterances,
)
from aican.features.hearing.abilities.transcribe.implementation.unfiltered import Unfiltered
from aican.features.hearing.domain.approval import approves
from aican.features.hearing.domain.noise import Hallucinations
from aican.features.hearing.domain.utterance import Dismissed, UtteranceRules
from aican.features.speaking.abilities.acknowledge.domain.candidates import fallback, pool_of
from aican.features.speaking.abilities.acknowledge.implementation.acknowledge import (
    Clips,
    record_acknowledgements,
)
from aican.features.speaking.abilities.acknowledge.implementation.claude_code import environment_of
from aican.features.speaking.abilities.announce.domain.wording import Wording
from aican.features.speaking.abilities.announce.implementation.announce import (
    Announcements,
    record_announcements,
)
from aican.features.speaking.abilities.mix.domain.ducking import DuckingRules
from aican.features.speaking.abilities.mix.domain.mixing import Layer, Mix, empty_mix
from aican.features.speaking.abilities.mix.implementation.player import Channel, Player
from aican.features.speaking.abilities.play_clip.implementation.clip_file import ClipStream
from aican.features.speaking.abilities.relay_tools.implementation.relay_tools import relay_tools
from aican.features.speaking.domain.text import sentences_of
from aican.features.understanding.abilities.understand.implementation.embeddings import load_encoder, router
from aican.features.understanding.abilities.understand.implementation.stop_file import StopFile
from aican.features.understanding.abilities.understand.implementation.understand import Understanding, follow
from aican.features.understanding.domain.meaning import Route
from aican.features.understanding.domain.text_stages import TextStage, through

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterable, Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_audio_source.ports import AudioSource
    from aican_kernel.bus import Bus
    from aican_speech.ports import Synthesis
    from aican_transcriber.ports import Transcriber
    from aican_transport.ports import Transport
    from aican_turn_detector.ports import TurnDetector
    from aican_voice_detector.ports import VoiceDetector
    from anyio.abc import ObjectReceiveStream, ObjectSendStream, TaskGroup, TaskStatus
    from anyio.streams.memory import MemoryObjectSendStream

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import (
        AdaptedSection,
        DuckingSettings,
        LocalControlSettings,
        Settings,
        ToolSoundSettings,
    )
    from aican.features.control.abilities.take_orders.domain.orders import Notification
    from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt, SessionUpdate
    from aican.features.conversation.abilities.hold_conversation.domain.ports import (
        Assistant,
        Interpreter,
        Telemetry,
    )
    from aican.features.conversation.abilities.hold_conversation.implementation.work_board import WorkBoard
    from aican.features.conversation.domain.turn_trace import Report
    from aican.features.hearing.abilities.transcribe.domain.ports import OwnWords
    from aican.features.speaking.abilities.acknowledge.implementation.acknowledge import Phrased
    from aican.features.speaking.abilities.hold_music.implementation.hold_music import HoldMusic
    from aican.features.speaking.abilities.mix.domain.played import Pause
    from aican.features.speaking.abilities.mix.domain.ports import Pauses
    from aican.features.understanding.abilities.understand.domain.ports import Flag

logger = logging.getLogger(__name__)


PATIENCE: Final = 0.05
VOICE: Final = "voice"
HOLD_MUSIC: Final = "hold_music"
STARTUP_MUSIC: Final = "startup_music"
CLIPS: Final = "clips"
ECHO_FILTER: Final = "echo_filter"
TELEMETRY: Final = "telemetry"
ACKNOWLEDGEMENT: Final = "acknowledgement"
RECORDING: Final = "recording"
REBUILT_IN_THE_MOUTH: Final = frozenset({VOICE, HOLD_MUSIC, CLIPS})


def _log_hearing(each: Dismissed | TurnChecked, silence: float) -> None:
    match each:
        case Dismissed(voice=voice, duration=lasted):
            logger.info("dismissed a sound of %.2f s holding %.2f s of voice", lasted, voice)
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
            switched(opened_voice_detector(settings.voice_activity, bus.publish))
        ),
        turn=await adapters.enter_async_context(switched(opened_turn_detector(settings.end_of_turn, bus.publish))),
        recognizer=await adapters.enter_async_context(
            switched(opened_transcriber(settings.speech_recognition, bus.publish))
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


def _echo_rules(settings: RapidfuzzEchoFilterSettings) -> EchoRules:
    return EchoRules(window=settings.window, fewest_words=settings.fewest_words, likeness=settings.likeness)


def _echo_filter(settings: Settings) -> RecentSayings | Unfiltered:
    match settings.echo_filter:
        case RapidfuzzEchoFilterSettings():
            return RecentSayings(
                likeness=RapidfuzzLikeness(), rules=_echo_rules(settings.echo_filter), clock=anyio.current_time
            )
        case NoEchoFilterSettings():
            return Unfiltered()
        case _:
            assert_never(settings.echo_filter)


def _echo_filter_opened(settings: Settings) -> AbstractAsyncContextManager[RecentSayings | Unfiltered]:
    return nullcontext(_echo_filter(settings))


def _retune_echo_filter(echo_filter: RecentSayings | Unfiltered, settings: Settings) -> None:
    match echo_filter, settings.echo_filter:
        case RecentSayings(), RapidfuzzEchoFilterSettings():
            echo_filter.rules = _echo_rules(settings.echo_filter)
        case _:
            pass


type _Reply = Order | Unrunnable | Unnamed


def _text_stages(language: LanguagePack, echo_filter: OwnWords, orders: DirectOrders) -> tuple[TextStage[_Reply], ...]:
    hallucinations = Hallucinations(texts=language.hallucinations, prefixes=language.hallucination_prefixes)
    return (HallucinationFilter(hallucinations), OwnWordsFilter(echo_filter), orders)


async def _route(
    each: Heard,
    events: ObjectSendStream[Event],
    utterances: ObjectSendStream[bytes],
    silence: float,
    player: Player,
) -> None:
    match each:
        case VoiceStarted(at=at):
            player.hear(talking=True)
            await events.send(SpeechStarted(at=at))
        case Speaking(at=at):
            await events.send(VoiceDetected(at=at))
        case Utterance(pcm=pcm, ended=ended):
            player.hear(talking=False)
            await events.send(SpeechEnded(at=ended))
            await utterances.send(pcm)
        case Dismissed():
            player.hear(talking=False)
            _log_hearing(each, silence)
            await events.send(SoundDismissed())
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


def _mix(settings: Settings, rate: int) -> Mix:
    return empty_mix(ducking=_ducking(settings.ducking, rate), held=_held(settings.tool_sound, rate))


@dataclass(frozen=True, slots=True, kw_only=True)
class _OrdersTaken:
    events: MemoryObjectSendStream[Event]

    def cut(self) -> None:
        self.events.send_nowait(CutAsked(at=anyio.current_time()))

    def notify(self, notification: Notification) -> None:
        self.events.send_nowait(
            NotificationAsked(
                sentence=notification.sentence, kind=notification.kind, expires_after=notification.expires_after
            )
        )


async def _take_orders(settings: LocalControlSettings, events: MemoryObjectSendStream[Event]) -> None:
    match settings.adapter:
        case "dbus":
            await take_orders(_OrdersTaken(events=events), settings.notifications, address=None)
        case "none":
            logger.info("local control is off: its adapter is none")
        case _:
            assert_never(settings.adapter)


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


def _understanding(settings: Settings, language: LanguagePack) -> Understanding:
    routes = language.acknowledgements
    onnx = settings.understanding.onnx
    encoder = load_encoder(onnx.model, onnx.file, onnx.tokenizer, onnx.revision)
    understanding = Understanding(
        scores=router(encoder, [route.examples for route in routes]), routes=_routes(settings, language)
    )
    logger.info("%d routes understood from %d examples", len(routes), sum(len(route.examples) for route in routes))
    return understanding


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

    async def close(self) -> None:
        await self.assistant.close()


def _stalls_told(telemetry: Telemetry) -> Callable[[float], None]:
    def stalled(waited: float) -> None:
        telemetry(AudioStalled(waited=waited))

    return stalled


@dataclass(frozen=True, slots=True, kw_only=True)
class _Echo:
    switch: Switched[RecentSayings | Unfiltered]

    def said(self, sentence: str, at: float, /) -> None:
        self.switch.current.said(sentence, at)

    def __call__(self, text: str, /) -> bool:
        return self.switch.current(text)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Telemetry:
    switch: Switched[ChosenTelemetry]

    def __call__(self, report: Report, /) -> None:
        self.switch.current.telemetry(report)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Told:
    hearing: Mapping[str, str | float | bool]
    speech: Mapping[str, str]


def _telemetry_of(settings: Settings, told: _Told) -> ChosenTelemetry:
    opentelemetry = settings.telemetry.opentelemetry
    return chosen_telemetry(
        anyio.current_time,
        opentelemetry.directory,
        kept_days(opentelemetry.retention),
        run_attributes(settings, hearing=told.hearing, speech=told.speech),
    )


def _telemetry_inputs(settings: Settings, told: _Told) -> tuple[object, ...]:
    opentelemetry = settings.telemetry.opentelemetry
    return (
        opentelemetry.directory,
        opentelemetry.retention,
        run_attributes(settings, hearing=told.hearing, speech=told.speech),
    )


@asynccontextmanager
async def _telemetry_opened(settings: Settings, told: _Told) -> AsyncGenerator[ChosenTelemetry]:
    chosen = _telemetry_of(settings, told)
    try:
        yield chosen
    finally:
        chosen.close()


@dataclass(slots=True, kw_only=True)
class _Parts:
    engine: Synthesis
    voice: Switched[Synthesis]
    standing: Standby[Synthesis] | None
    clips: Clips
    announcements: Announcements
    recordings: ClipStream
    hold_music: Switched[HoldMusic | None]
    startup_music: HoldMusic | None
    target: Synthesis
    revoicing: anyio.CancelScope
    phrasing: Switched[Phrased | None]


def _mouth_of(base: Mouth, parts: _Parts) -> Mouth:
    return replace(
        base,
        voice=partial(voice_streamed, parts.engine),
        recordings=parts.recordings,
        acknowledgement=Acknowledged(phrasing=parts.phrasing, clips=parts.clips),
        announcement=parts.announcements,
        voice_lost=parts.announcements.voice_lost,
        voice_starting=parts.announcements.voice_starting,
        hold_music=parts.hold_music.current,
        notification_voice=partial(voice_of, parts.engine),
    )


def _clips(understanding: Understanding, language: LanguagePack, last: str | None) -> Clips:
    return Clips(
        draw=secrets.choice,
        kind=lambda words: pool_of(understanding(words).route, words, routes=len(language.acknowledgements)),
        last=last,
    )


async def _recorded_before(announcements: Announcements, engine: Synthesis) -> None:
    await record_announcements(announcements, engine.cache("announcements").stored)


async def _record(clips: Clips, announcements: Announcements, engine: Synthesis, language: LanguagePack) -> None:
    acknowledging = engine.cache("acknowledgements")
    await record_acknowledgements(
        clips,
        acknowledging,
        [
            *(route.sentences for route in language.acknowledgements),
            language.neutral_acknowledgements,
            language.neutral_question_acknowledgements,
        ],
    )
    announcing = engine.cache("announcements")
    await record_announcements(announcements, announcing)
    await acknowledging.prune()
    await announcing.prune()


@dataclass(slots=True, kw_only=True)
class _Running:
    settings: Settings
    told: _Told
    voice_ready: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class _Kit:
    language: LanguagePack
    rate: int
    player: Player
    input_processing: Processed | Unprocessed
    echo_filter: _Echo
    telemetry: _Telemetry
    understanding: Understanding
    orders: DirectOrders
    parts: _Parts
    ports: _Ports
    bus: Bus
    voice_watch: Watch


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
    await tunable.kit.bus.publish(Ready(brick=brick))


async def _rebuilt_into_the_mouth(readies: AsyncIterable[Ready], tunable: _Tunable) -> None:
    async for ready in readies:
        if ready.brick in REBUILT_IN_THE_MOUTH:
            await tunable.rebuilds.send(_mouth_of(tunable.base, tunable.kit.parts))
            await tunable.events.send(Rebuilt())


def _hold_music_opening(
    settings: Settings, speaker: Channel, bus: Bus
) -> AbstractAsyncContextManager[HoldMusic | None]:
    context = Context(brick=HOLD_MUSIC, clock=anyio.current_time, publish=bus.publish)
    opening = music_opened(settings.hold_music, settings.hold_music, speaker, context, "hold music")
    return published(HOLD_MUSIC, opening, bus.publish)


def _startup_music_opening(
    settings: Settings, speaker: Channel, bus: Bus
) -> AbstractAsyncContextManager[HoldMusic | None]:
    context = Context(brick=STARTUP_MUSIC, clock=anyio.current_time, publish=bus.publish)
    opening = music_opened(settings.hold_music.startup, settings.hold_music, speaker, context, "startup music")
    return published(STARTUP_MUSIC, opening, bus.publish)


async def _rebuild_hold_music(tunable: _Tunable, running: Settings, settings: Settings) -> None:
    if not hold_music_changed(running, settings):
        return
    speaker = tunable.kit.player.channel(Layer.MUSIC)
    await tunable.kit.parts.hold_music.switch(_hold_music_opening(settings, speaker, tunable.kit.bus))
    logger.info("hold music rebuilt: %s", settings.hold_music.adapter)


async def _rebuild_echo_filter(tunable: _Tunable, running: Settings, settings: Settings) -> None:
    if running.echo_filter.adapter == settings.echo_filter.adapter:
        _retune_echo_filter(tunable.kit.echo_filter.switch.current, settings)
        return
    await tunable.kit.echo_filter.switch.switch(
        published(ECHO_FILTER, _echo_filter_opened(settings), tunable.kit.bus.publish)
    )
    logger.info("echo filter rebuilt: %s", settings.echo_filter.adapter)


async def _rebuild_telemetry(tunable: _Tunable, running: Settings, settings: Settings) -> None:
    told = _Told(hearing=tunable.kit.ports.attributes(), speech=tunable.kit.parts.target.attributes)
    before = _telemetry_inputs(running, tunable.running.told)
    tunable.running.told = told
    if exports_telemetry(os.environ) or before == _telemetry_inputs(settings, told):
        return
    await tunable.kit.telemetry.switch.switch(
        published(TELEMETRY, _telemetry_opened(settings, told), tunable.kit.bus.publish)
    )


def _rebuild_recordings(tunable: _Tunable, running: Settings, settings: Settings) -> None:
    if running.clips == settings.clips:
        return
    tunable.kit.parts.recordings = replace(tunable.kit.parts.recordings, volume=settings.clips.volume)


async def _unheard(_pcm: bytes) -> None:
    return None


async def _revoice(tunable: _Tunable) -> None:
    parts = tunable.kit.parts
    language = tunable.kit.language
    engine, standing = parts.target, parts.standing
    with anyio.CancelScope() as scope:
        parts.revoicing.cancel()
        parts.revoicing = scope
        logger.info("voicing the clips for %s; the clips already voiced play until then", engine.fingerprint)
        clips = _clips(tunable.kit.understanding, language, parts.clips.last)
        announcements = Announcements(wording=_wording(language))
        await _record(clips, announcements, engine, language)
        parts.engine = engine
        if standing is not None:
            standing.adopt()
            parts.standing = None
        parts.clips = clips
        parts.announcements = announcements
        await _send_rebuilt(tunable, VOICE)


async def _rebuild_voice(tunable: _Tunable, running: Settings, settings: Settings) -> tuple[Settings, bool]:
    if not voice_changed(running, settings):
        return settings, False
    parts = tunable.kit.parts
    language = tunable.kit.language
    standby = await parts.voice.standby(opened_speech(settings, language, tunable.kit.bus.publish))
    engine = standby.port
    match await engine.stream(language.voice_lost, _unheard):
        case SynthesisFailed(reason=reason):
            logger.warning("the voice is kept, the speech server refused %s: %s", engine.fingerprint, reason)
            standby.drop()
            return kept_voice(settings, running=running), False
        case None:
            pass
    if parts.standing is None and engine.fingerprint == parts.engine.fingerprint:
        standby.adopt()
        parts.engine = parts.target = engine
        return settings, True
    previous, parts.standing, parts.target = parts.standing, standby, engine
    if previous is not None:
        previous.drop()
    _ = tunable.tasks.start_soon(_revoice, tunable)
    return settings, False


def _route_of(understanding: Understanding) -> Callable[[str], str | None]:
    def route_of(words: str) -> str | None:
        route = understanding(words).route
        return None if route is None else understanding.routes[route].name

    return route_of


def _phrasing_wiring(tunable: _Tunable) -> PhrasingWiring:
    parts = tunable.kit.parts

    async def voice(sentence: str) -> bytes | None:
        return await voice_of(parts.engine, sentence)

    return PhrasingWiring(
        voice=voice,
        route_of=_route_of(tunable.kit.understanding),
        telemetry=tunable.kit.telemetry,
        wording=tunable.kit.language.phrasing,
        environment=environment_of(os.environ),
    )


def _acknowledgement_opened(tunable: _Tunable, settings: Settings) -> AbstractAsyncContextManager[Phrased | None]:
    return published(
        ACKNOWLEDGEMENT, phrasing(settings.acknowledgement, _phrasing_wiring(tunable)), tunable.kit.bus.publish
    )


async def _rebuild_acknowledgement(tunable: _Tunable, running: Settings, settings: Settings) -> None:
    if running.acknowledgement == settings.acknowledgement:
        return
    await tunable.kit.parts.phrasing.switch(_acknowledgement_opened(tunable, settings))


def _tables_changed(before: AdaptedSection, after: AdaptedSection) -> bool:
    return (before.adapter, before.tables()) != (after.adapter, after.tables())


async def _rebuild_voice_detector(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    if not _tables_changed(running.voice_activity, settings.voice_activity):
        return settings
    try:
        await tunable.kit.ports.detector.switch(opened_voice_detector(settings.voice_activity, tunable.kit.bus.publish))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the voice detector is kept, the new one could not start: %s", error)
        return kept(settings, running, "voice_activity")
    logger.info("voice detector rebuilt: %s", settings.voice_activity.adapter)
    return settings


async def _rebuild_turn_detector(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    ports = tunable.kit.ports
    if not _tables_changed(running.end_of_turn, settings.end_of_turn):
        refusal = refusal_of(ports.turn.current, settings.end_of_turn.silence)
        if refusal is None:
            return settings
        logger.warning("the end of turn is kept: %s", refusal)
        return kept(settings, running, "end_of_turn")
    try:
        await ports.turn.switch(opened_turn_detector(settings.end_of_turn, tunable.kit.bus.publish))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the turn detector is kept, the new one could not start: %s", error)
        return kept(settings, running, "end_of_turn")
    logger.info("turn detector rebuilt: %s", settings.end_of_turn.adapter)
    return settings


async def _rebuild_transcriber(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    if not _tables_changed(running.speech_recognition, settings.speech_recognition):
        return settings
    try:
        await tunable.kit.ports.recognizer.switch(
            opened_transcriber(settings.speech_recognition, tunable.kit.bus.publish)
        )
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the speech recognizer is kept, the new one could not start: %s", error)
        return kept(settings, running, "speech_recognition")
    logger.info("speech recognizer rebuilt: %s", settings.speech_recognition.adapter)
    return settings


async def _rebuild_hearing(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    voiced = await _rebuild_voice_detector(tunable, running, settings)
    judged = await _rebuild_turn_detector(tunable, running, voiced)
    return await _rebuild_transcriber(tunable, running, judged)


async def _rebuild(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    heard = await _rebuild_hearing(tunable, running, settings)
    await _rebuild_echo_filter(tunable, running, heard)
    await _rebuild_hold_music(tunable, running, heard)
    _rebuild_recordings(tunable, running, heard)
    taken, swapped = await _rebuild_voice(tunable, running, heard)
    await _rebuild_telemetry(tunable, running, taken)
    await _rebuild_acknowledgement(tunable, running, taken)
    if swapped:
        await _send_rebuilt(tunable, VOICE)
    if hold_music_changed(running, taken):
        await _send_rebuilt(tunable, HOLD_MUSIC)
    if running.clips != taken.clips:
        await _send_rebuilt(tunable, CLIPS)
    return taken


async def _retune(tunable: _Tunable, settings: Settings) -> Settings:
    taken = await _rebuild(tunable, tunable.running.settings, settings)
    tunable.running.settings = taken
    tunable.kit.player.retune(
        ducking=_ducking(taken.ducking, tunable.kit.rate), held=_held(taken.tool_sound, tunable.kit.rate)
    )
    tunable.kit.understanding.reroute(_routes(taken, tunable.kit.language))
    tunable.kit.input_processing.retune(taken.input_processing)
    await tunable.tunings.send(_tuning(taken, tunable.kit.ports))
    await tunable.events.send(
        Reconfigured(
            settle=taken.end_of_turn.settle,
            hold_music_delay=taken.hold_music.delay,
            unanswered_after=taken.assistant.claude_code.unanswered_after,
        )
    )
    logger.info(
        "reloaded settings handed to the input processing, listening, transcription, the mix, the voice and turn taking"
    )
    return taken


@dataclass(frozen=True, slots=True, kw_only=True)
class AssistantSide:
    assistant: Assistant
    updates: ObjectReceiveStream[SessionUpdate]
    board: WorkBoard


async def _relay_updates(side: AssistantSide, events: ObjectSendStream[Event]) -> None:
    async for update in side.updates:
        match update:
            case AgentMessageChunk(text=text, recording=recording, closing=closing):
                recordings = () if recording is None else (recording,)
                await events.send(Asked(sentences=(*sentences_of(text), *recordings), ending=closing))
            case _:
                for event in side.board.events_of(update, anyio.current_time()):
                    await events.send(event)


async def _greet(tunable: _Tunable, greeting: str) -> None:
    watch = tunable.kit.voice_watch
    if not await watch.settled():
        logger.info("the speech server is loading: what is heard is dropped until it is ready")
        await tunable.events.send(VoiceLoading())
    await watch.until_ready()
    tunable.running.voice_ready = True
    logger.info("the speech server is ready: what is heard is taken from now on")
    await tunable.events.send(VoiceReady(sentences=sentences_of(tunable.kit.language.voice_ready)))
    await tunable.events.send(Asked(sentences=sentences_of(greeting), ending=False))
    await _revoice(tunable)


type Retune = Callable[[Settings], Awaitable[Settings]]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Hearing:
    events: ObjectSendStream[Event]
    utterances: ObjectSendStream[bytes]
    running: _Running
    player: Player
    understanding: Understanding
    language: LanguagePack
    stages: tuple[TextStage[_Reply], ...]
    phrasing: Switched[Phrased | None]

    async def heard(self, each: Heard) -> None:
        await _route(each, self.events, self.utterances, self.running.settings.end_of_turn.silence, self.player)

    async def transcribed(self, text: str, /) -> None:
        match through(self.stages, text):
            case None:
                await self._send(text, noise=True, ordered=None)
            case str() as words:
                await self._send(words, noise=False, ordered=None)
            case reply:
                await self._send(text, noise=False, ordered=_ordering(reply))

    async def _send(self, text: str, *, noise: bool, ordered: Ordering | None) -> None:
        meaning = None if noise else self.understanding(text)
        stops = meaning is not None and meaning.stops
        answered = meaning is not None and meaning.answers
        approving = not noise and approves(text, self.language.approvals)
        if not noise and ordered is None and self.running.voice_ready:
            anticipate(self.phrasing, text)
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
        case Order() | Unrunnable():
            return Ordering.NAMED
        case Unnamed():
            return Ordering.UNNAMED


def _tool_commands(settings: Settings) -> tuple[ToolCommands, ...]:
    return tuple(
        ToolCommands(
            alias=tool.alias,
            commands=tuple(
                Command(name=each.tool.name, title=each.tool.title or each.tool.name, action=each.action)
                for each in accepted_commands(settings.command_sheets, tool)
            ),
        )
        for tool in declared_tools(settings)
    )


def _tool_watch(tools: tuple[ToolCommands, ...]) -> ToolWatch:
    watched = (watched_of(tool.alias, tuple(each.action for each in tool.commands)) for tool in tools)
    return ToolWatch(tools=tuple(each for each in watched if each is not None))


def _direct_orders(
    settings: Settings, language: LanguagePack, tools: tuple[ToolCommands, ...], watch: ToolWatch
) -> DirectOrders:
    grammar = hassil_grammar(language.code, language.orders, standard_domains(), names_of(tools))
    logger.info("direct orders: %d tools with %d accepted commands", len(tools), sum(len(t.commands) for t in tools))
    return DirectOrders(
        grammar=grammar,
        tools=tools,
        bus=SessionBus(timeout=settings.command_sheets.dbus.timeout),
        players=watch.running,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _RunningOrders:
    direct: DirectOrders

    async def run(self, words: str, /) -> str | None:
        match self.direct.recognize(words):
            case Order() as order:
                return await self._outcome(order)
            case Unrunnable(reason=reason):
                return reason
            case Unnamed() as unnamed:
                return await self.direct.run_unnamed(unnamed)
            case NotAnOrder():
                return "the words are no longer an order the bridge recognises"

    async def _outcome(self, order: Order) -> str | None:
        match await self.direct.run(order):
            case Done():
                return None
            case Failed(reason=reason):
                return reason


def _base_mouth(settings: Settings, side: AssistantSide, kit: _Kit) -> Mouth:
    parts = kit.parts
    understanding = kit.understanding
    return Mouth(
        voice=partial(voice_streamed, parts.engine),
        recordings=parts.recordings,
        speaker=kit.player.channel(Layer.VOICE),
        clip_speaker=kit.player.channel(Layer.CLIP),
        assistant=_FollowingStops(
            assistant=side.assistant,
            understanding=understanding,
            flag=StopFile(settings.assistant.claude_code.stop_flag),
        ),
        rate=kit.rate,
        clock=anyio.current_time,
        acknowledgement=Acknowledged(phrasing=parts.phrasing, clips=parts.clips),
        understood=_interpreting(understanding),
        announcement=parts.announcements,
        voice_lost=parts.announcements.voice_lost,
        settle=settings.end_of_turn.settle,
        hold_music=parts.hold_music.current,
        hold_music_delay=settings.hold_music.delay,
        unanswered=sentences_of(kit.language.unanswered),
        unanswered_after=settings.assistant.claude_code.unanswered_after,
        telemetry=kit.telemetry,
        said_aloud=kit.echo_filter.said,
        refuse_tools=StopFile(settings.assistant.claude_code.stop_flag).hoist,
        news=_news(kit.language),
        notification_voice=partial(voice_of, parts.engine),
        orders=_RunningOrders(direct=kit.orders),
        voice_ready=False,
        voice_starting=parts.announcements.voice_starting,
        startup_music=parts.startup_music,
    )


def _told_pauses(events: MemoryObjectSendStream[Event]) -> Pauses:
    def tell(pause: Pause, /) -> None:
        events.send_nowait(PlaybackPaused(at=pause.at) if pause.paused else PlaybackResumed(at=pause.at))

    return tell


@dataclass(frozen=True, slots=True, kw_only=True)
class Wiring:
    transport: Transport
    bus: Bus
    clips: AudioSource


def _routed_by_none() -> AbstractAsyncContextManager[Phrased | None]:
    return nullcontext(None)


async def converse(
    settings: Settings,
    language: LanguagePack,
    side: AssistantSide,
    wiring: Wiring,
    *,
    task_status: TaskStatus[Retune] = anyio.TASK_STATUS_IGNORED,
) -> None:
    transport, bus = wiring.transport, wiring.bus
    events_in, events_out = anyio.create_memory_object_stream[Event](math.inf)
    frames_in, frames_out = anyio.create_memory_object_stream[Frame](math.inf)
    utterances_in, utterances_out = anyio.create_memory_object_stream[bytes](math.inf)
    tunings_in, tunings_out = anyio.create_memory_object_stream[Tuning](math.inf)
    rebuilds_in, rebuilds_out = anyio.create_memory_object_stream[Mouth](math.inf)
    input_processing = chosen_input(settings.input_processing, RATE)
    understanding = await anyio.to_thread.run_sync(_understanding, settings, language)
    tools = _tool_commands(settings)
    watch = _tool_watch(tools)
    orders = _direct_orders(settings, language, tools, watch)
    running = _Running(settings=settings, told=_Told(hearing={}, speech={}))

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
        AsyncExitStack() as adapters,
    ):
        recording = await adapters.enter_async_context(
            published(
                RECORDING,
                chosen_recording(settings.recording, RATE, anyio.current_time, time.time),
                bus.publish,
            )
        )
        tool_sound = await tool_sound_entered(adapters, settings.tool_sound, bus.publish)
        echo_filter = _Echo(
            switch=await adapters.enter_async_context(
                switched(published(ECHO_FILTER, _echo_filter_opened(settings), bus.publish))
            )
        )
        voice_watch = await adapters.enter_async_context(watching(bus, SPEECH_SYNTHESIS))
        voice = await adapters.enter_async_context(switched(opened_speech(settings, language, bus.publish)))
        engine = voice.current
        ports = await _entered_ports(adapters, settings, bus)
        running.told = _Told(hearing=ports.attributes(), speech=engine.attributes)
        telemetry = _Telemetry(
            switch=await adapters.enter_async_context(
                switched(published(TELEMETRY, _telemetry_opened(settings, running.told), bus.publish))
            )
        )
        acknowledging = await adapters.enter_async_context(switched(_routed_by_none()))
        player = Player(
            clock=anyio.current_time,
            reference=input_processing.played(recording.played),
            pauses=_told_pauses(events_in),
            mix=_mix(settings, RATE),
        )
        music = player.channel(Layer.MUSIC)
        hold_music = await adapters.enter_async_context(switched(_hold_music_opening(settings, music, bus)))
        startup_music = await adapters.enter_async_context(_startup_music_opening(settings, music, bus))
        readies = await adapters.enter_async_context(bus.subscribed(Ready))
        hearing = _Hearing(
            events=events_in,
            utterances=utterances_in,
            running=running,
            player=player,
            understanding=understanding,
            language=language,
            stages=_text_stages(language, echo_filter, orders),
            phrasing=acknowledging,
        )
        greeting = secrets.choice(language.greetings)
        parts = _Parts(
            engine=engine,
            voice=voice,
            standing=None,
            clips=_clips(understanding, language, greeting),
            announcements=Announcements(wording=_wording(language)),
            recordings=ClipStream(
                source=wiring.clips,
                volume=settings.clips.volume,
                rate=RATE,
            ),
            hold_music=hold_music,
            startup_music=startup_music,
            target=engine,
            revoicing=anyio.CancelScope(),
            phrasing=acknowledging,
        )
        await _recorded_before(parts.announcements, engine)
        kit = _Kit(
            language=language,
            rate=RATE,
            player=player,
            input_processing=input_processing,
            echo_filter=echo_filter,
            telemetry=telemetry,
            understanding=understanding,
            orders=orders,
            parts=parts,
            ports=ports,
            bus=bus,
            voice_watch=voice_watch,
        )
        tasks = await adapters.enter_async_context(anyio.create_task_group())
        tunable = _Tunable(
            kit=kit,
            running=running,
            tunings=tunings_in,
            events=events_in,
            base=_base_mouth(settings, side, kit),
            rebuilds=rebuilds_in,
            tasks=tasks,
        )

        _ = tasks.start_soon(_rebuilt_into_the_mouth, readies, tunable)
        _ = tasks.start_soon(
            carry,
            transport,
            player,
            recording.heard(input_processing.heard(frames_in.send)),
            _stalls_told(telemetry),
            settings.transport.listened,
        )
        _ = tasks.start_soon(recording.keep)
        _ = tasks.start_soon(input_processing.follow)
        if tool_sound is not None:
            _ = tasks.start_soon(relay_tools, tool_sound, player.channel(Layer.TOOLS))
        _ = tasks.start_soon(
            listen,
            _ears(settings, RATE, ports),
            with_pauses(frames_out, PATIENCE),
            hearing.heard,
            anyio.current_time,
            tunings_out,
        )
        _ = tasks.start_soon(
            transcribe_utterances,
            Transcription(recognizer=Recognizing(switch=ports.recognizer), rate=RATE, language=language.code),
            utterances_out,
            hearing.transcribed,
        )
        _ = tasks.start_soon(hold_conversation, tunable.base, events_out, events_in.clone(), rebuilds_out)
        _ = tasks.start_soon(_relay_updates, side, events_in)
        _ = tasks.start_soon(_take_orders, settings.local_control, events_in)
        _ = tasks.start_soon(partial(watch_tools, watch, address=None))
        _ = tasks.start_soon(_greet, tunable, greeting)
        await acknowledging.switch(_acknowledgement_opened(tunable, settings))
        task_status.started(partial(_retune, tunable))
