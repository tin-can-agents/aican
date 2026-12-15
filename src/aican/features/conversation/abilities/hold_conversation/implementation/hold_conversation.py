import logging
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, assert_never

import anyio
from aican_audio.pcm import SAMPLE_BYTES, duration

from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
from aican.features.conversation.abilities.hold_conversation.domain.news import notes_of, told
from aican.features.conversation.domain.turn_taking import (
    Acknowledge,
    AcknowledgementMissed,
    AcknowledgementReady,
    Announce,
    AnswerLasted,
    Asked,
    AwaitAnswer,
    AwaitClipBack,
    AwaitConfirmation,
    AwaitExpiry,
    AwaitHold,
    AwaitSilence,
    CancelSynthesis,
    CancelTurn,
    ClipBackDue,
    Command,
    ConfirmationLasted,
    ConfirmOrder,
    CutOff,
    Dropped,
    Ending,
    Event,
    Forward,
    HandOverTransport,
    HoldLasted,
    Interjected,
    KeepSession,
    Kept,
    Leave,
    NotificationExpired,
    NotificationUnvoiced,
    NotificationVoiced,
    OrderDone,
    OrderFailed,
    OrderRan,
    PauseListening,
    Play,
    PlayAcknowledgement,
    Recording,
    RefuseTools,
    ResumeListening,
    RunOrder,
    Said,
    SayAgentFailed,
    SayNotification,
    SayTransportChanged,
    SayTransportFailed,
    SayVoiceFailed,
    SayVoiceStarting,
    SetClipAside,
    SilenceLasted,
    StartHoldMusic,
    StartStartupMusic,
    StopClip,
    StopHoldMusic,
    StopPlaying,
    StopRequestedMusic,
    StopStartupMusic,
    SynthesisFailed,
    Synthesize,
    Synthesized,
    TakeRebuilt,
    Tell,
    TurnSettings,
    Voiced,
    VoiceNotification,
    WarnVoiceLost,
    WarnWorkRunning,
    awaits_yes,
    new_conversation,
    step,
)
from aican.features.conversation.domain.turn_trace import (
    NOTHING_TRACED,
    Acknowledged,
    Trace,
    close,
    forwarded,
    observe,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Awaitable, Callable, Generator
    from datetime import datetime

    from anyio.abc import ObjectSendStream, TaskGroup, TaskStatus
    from anyio.streams.memory import MemoryObjectReceiveStream

    from aican.features.conversation.abilities.hold_conversation.domain.news import NewsWording
    from aican.features.conversation.abilities.hold_conversation.domain.ports import (
        Acknowledgement,
        AgentFailedNotice,
        Announcement,
        Assistant,
        ClipSpeaker,
        Handover,
        HoldMusic,
        Interpreter,
        Listening,
        NotificationVoice,
        OrderConfirmation,
        Orders,
        Recordings,
        RequestedMusic,
        Retiring,
        Telemetry,
        ToolsRefusal,
        TransportNotice,
        Voice,
        VoiceFailedNotice,
        VoiceLostWarning,
        VoiceSpeaker,
        VoiceStartingNotice,
        Written,
    )
    from aican.features.conversation.domain.end_of_turn import EndOfTurn
    from aican.features.conversation.domain.turn_trace import Report

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Mouth:
    voice: Voice
    recordings: Recordings
    speaker: VoiceSpeaker
    clip_speaker: ClipSpeaker
    assistant: Assistant
    rate: int
    clock: Callable[[], float]
    now: Callable[[], datetime]
    sleep: Callable[[float], Awaitable[None]]
    acknowledgement: Acknowledgement
    understood: Interpreter
    announcement: Announcement
    voice_lost: VoiceLostWarning
    end_of_turn: EndOfTurn
    hold_music: HoldMusic | None
    hold_music_delay: float
    unanswered: tuple[str, ...]
    work_running: tuple[str, ...]
    unanswered_after: float
    answered_most_words: int
    end_question: tuple[str, ...]
    confirm_within: float
    telemetry: Telemetry
    refuse_tools: ToolsRefusal
    news: NewsWording
    notification_voice: NotificationVoice
    orders: Orders
    order_done: OrderConfirmation
    voice_ready: bool
    voice_starting: VoiceStartingNotice
    voice_failed: VoiceFailedNotice
    voice_failed_written: Written
    startup_music: HoldMusic | None
    retiring: Retiring
    listening: Listening
    requested_music: RequestedMusic
    transport_changed: TransportNotice
    transport_failed: TransportNotice
    agent_failed: AgentFailedNotice
    transport_handed_over: Handover


@dataclass(slots=True)
class _Voicings:
    running: int = 0
    ended: anyio.Event = field(default_factory=anyio.Event)

    @contextmanager
    def held(self) -> Generator[None]:
        self.running += 1
        try:
            yield
        finally:
            self.running -= 1
            ended, self.ended = self.ended, anyio.Event()
            ended.set()

    async def all_ended(self) -> None:
        while self.running:
            await self.ended.wait()


@dataclass(slots=True)
class _Shell:
    rebuilds: MemoryObjectReceiveStream[Mouth]
    voicings: _Voicings = field(default_factory=_Voicings)
    scopes: list[anyio.CancelScope] = field(default_factory=list)
    startup_scopes: list[anyio.CancelScope] = field(default_factory=list)
    syntheses: dict[int, anyio.CancelScope] = field(default_factory=dict)
    trace: Trace = field(default=NOTHING_TRACED)


async def _voiced(mouth: Mouth, said: Said, hear: Callable[[bytes], Awaitable[None]]) -> bool:
    if isinstance(said, Recording):
        return await mouth.recordings(said.path, hear)
    return await mouth.voice(said, hear)


@dataclass(slots=True)
class _Voicing:
    started: float
    first: float | None = None
    spoken: float = 0.0


async def _synthesize(mouth: Mouth, emit: ObjectSendStream[Event], order: Synthesize) -> None:
    voicing = _Voicing(started=mouth.clock())

    async def hear(pcm: bytes) -> None:
        at, lasting = mouth.clock(), duration(pcm, mouth.rate)
        if voicing.first is None:
            voicing.first = at
            logger.info("first audio in %.2f s: %r", at - voicing.started, order.sentence)
        voicing.spoken += lasting
        await emit.send(Voiced(ticket=order.ticket, pcm=pcm, duration=lasting, at=at))

    if not await _voiced(mouth, order.sentence, hear):
        await emit.send(SynthesisFailed(ticket=order.ticket))
        return
    ready = mouth.clock()
    logger.info("voice in %.2f s for %.1f s of speech: %r", ready - voicing.started, voicing.spoken, order.sentence)
    await emit.send(Synthesized(ticket=order.ticket, at=ready))


async def _synthesize_within(
    mouth: Mouth, emit: ObjectSendStream[Event], shell: _Shell, order: Synthesize, scope: anyio.CancelScope
) -> None:
    try:
        with shell.voicings.held(), scope:
            await _synthesize(mouth, emit, order)
    finally:
        _ = shell.syntheses.pop(order.ticket, None)


def _start_synthesis(
    mouth: Mouth, emit: ObjectSendStream[Event], tasks: TaskGroup, shell: _Shell, order: Synthesize
) -> None:
    scope = anyio.CancelScope()
    shell.syntheses[order.ticket] = scope
    _ = tasks.start_soon(_synthesize_within, mouth, emit, shell, order, scope)


def _cancel_synthesis(shell: _Shell, order: CancelSynthesis) -> None:
    shell.syntheses.pop(order.ticket, anyio.CancelScope()).cancel()
    logger.info("synthesis %d cancelled", order.ticket)


async def _forward(mouth: Mouth, shell: _Shell, command: Forward) -> None:
    if command.pieces > 1:
        logger.info("joined %d pieces said with pauses", command.pieces)
    mouth.telemetry(forwarded(shell.trace, mouth.clock(), command, mouth.understood(command.text)))
    if command.ran:
        logger.info("orders the bridge ran told to the assistant: %d", len(command.ran))
    await mouth.assistant.prompt(
        Prompt(text=command.text, interrupted=command.interrupted, notes=notes_of(command, mouth.news))
    )


async def _reach(mouth: Mouth, shell: _Shell, command: Forward | CancelTurn) -> None:
    match command:
        case Forward():
            await _forward(mouth, shell, command)
        case CancelTurn():
            await mouth.assistant.cancel()
        case _:
            assert_never(command)


async def _choose_acknowledgement(mouth: Mouth, emit: ObjectSendStream[Event], order: Acknowledge) -> None:
    clip = await mouth.acknowledgement(order.words)
    if clip is None:
        logger.info("no acknowledgement for %r", order.words)
        await emit.send(AcknowledgementMissed(ticket=order.ticket))
        return
    sentence, pcm = clip
    await emit.send(AcknowledgementReady(ticket=order.ticket, words=order.words, sentence=sentence, pcm=pcm))


async def _aside(mouth: Mouth, emit: ObjectSendStream[Event], command: Acknowledge | RunOrder) -> None:
    match command:
        case Acknowledge():
            await _choose_acknowledgement(mouth, emit, command)
        case RunOrder():
            await _run_order(mouth, emit, command)
        case _:
            assert_never(command)


async def _run_order(mouth: Mouth, emit: ObjectSendStream[Event], order: RunOrder) -> None:
    match await mouth.orders.run(order.text):
        case OrderDone() as done:
            logger.info("ran the order %r", order.text)
            await emit.send(OrderRan(text=order.text, done=done, at=mouth.clock(), ran_at=mouth.now()))
        case failure:
            logger.info("the order failed: %s", failure)
            await emit.send(OrderFailed(text=order.text, reason=failure, at=mouth.clock()))


def _interject(mouth: Mouth, pcm: bytes) -> Interjected:
    at = mouth.clock()
    mouth.speaker.play(pcm)
    return Interjected(duration=duration(pcm, mouth.rate), uninterruptible_for=0.0, at=at)


def _acknowledge(mouth: Mouth, order: PlayAcknowledgement) -> Interjected:
    interjected = _interject(mouth, order.pcm)
    mouth.telemetry(Acknowledged(sentence=order.sentence, words=order.words, at=mouth.clock()))
    logger.info("acknowledged with %r", order.sentence)
    return interjected


def _announce(mouth: Mouth, order: Announce) -> Interjected | None:
    clip = mouth.announcement(order.at_work)
    if clip is None:
        logger.info("no announcement ready for %d agents at work", order.at_work)
        return None
    sentence, pcm = clip
    logger.info("announced %r", sentence)
    return _interject(mouth, pcm)


def _say_voice_starting(mouth: Mouth) -> Interjected | None:
    clip = mouth.voice_starting()
    if clip is None:
        logger.info("no recorded notice says that the voice is starting: it is recorded once the voice is ready")
        return None
    sentence, pcm = clip
    logger.info("the voice is starting, said with %r", sentence)
    return _interject(mouth, pcm)


async def _say_voice_failed(mouth: Mouth) -> Interjected | None:
    clip = mouth.voice_failed()
    if clip is not None:
        sentence, pcm = clip
        logger.warning("the voice could not start, said with %r", sentence)
        return _interject(mouth, pcm)
    if await mouth.voice_failed_written():
        logger.warning("the voice could not start, written on the transport: no recorded notice says it yet")
    else:
        logger.warning("the voice could not start, and neither a recorded notice nor the transport can say so")
    return None


async def _say_readiness(
    mouth: Mouth,
    order: SayVoiceStarting | SayVoiceFailed | SayTransportChanged | SayTransportFailed | SayAgentFailed,
) -> Interjected | None:
    match order:
        case SayTransportChanged() | SayTransportFailed() | SayAgentFailed():
            return _say_notice(mouth, order)
        case SayVoiceStarting():
            return _say_voice_starting(mouth)
        case SayVoiceFailed():
            return await _say_voice_failed(mouth)
        case _:
            assert_never(order)


def _confirm_order(mouth: Mouth, order: ConfirmOrder) -> Interjected | None:
    clip = mouth.order_done(order.done.order, order.done.channel, at_limit=order.done.at_limit)
    if clip is None:
        logger.info("no confirmation of an order is ready: it is recorded once the voice is ready")
        return None
    sentence, pcm = clip
    logger.info("confirmed the order with %r", sentence)
    return _interject(mouth, pcm)


def _warn_voice_lost(mouth: Mouth) -> Interjected | None:
    clip = mouth.voice_lost()
    if clip is None:
        logger.warning("the voice is lost and no warning is ready to say so")
        return None
    sentence, pcm = clip
    logger.warning("the voice is lost, warned with %r", sentence)
    return _interject(mouth, pcm)


async def _await_silence(mouth: Mouth, emit: ObjectSendStream[Event], order: AwaitSilence) -> None:
    wait = order.lasting if order.until is None else order.until - mouth.clock()
    await mouth.sleep(max(0.0, wait))
    await emit.send(SilenceLasted(ticket=order.ticket, at=mouth.clock()))


async def _await_hold(mouth: Mouth, emit: ObjectSendStream[Event], order: AwaitHold) -> None:
    await mouth.sleep(order.after)
    await emit.send(HoldLasted(ticket=order.ticket))


async def _await_answer(mouth: Mouth, emit: ObjectSendStream[Event], order: AwaitAnswer) -> None:
    await mouth.sleep(order.after)
    await emit.send(AnswerLasted(ticket=order.ticket))


async def _await_expiry(mouth: Mouth, emit: ObjectSendStream[Event], order: AwaitExpiry) -> None:
    await mouth.sleep(order.after)
    await emit.send(NotificationExpired(ticket=order.ticket))


async def _voice_notification(
    mouth: Mouth, emit: ObjectSendStream[Event], voicings: _Voicings, order: VoiceNotification
) -> None:
    with voicings.held():
        pcm = await mouth.notification_voice(order.sentence)
    if pcm is None:
        logger.warning("the notification %r could not be voiced", order.sentence)
        await emit.send(NotificationUnvoiced(ticket=order.ticket))
        return
    logger.info("notification voiced: %r", order.sentence)
    await emit.send(NotificationVoiced(ticket=order.ticket, pcm=pcm))


async def _await_clip_back(mouth: Mouth, emit: ObjectSendStream[Event], order: AwaitClipBack) -> None:
    await mouth.sleep(max(0.0, order.until - mouth.clock()))
    await emit.send(ClipBackDue(ticket=order.ticket, at=mouth.clock()))


def _set_clip_aside(mouth: Mouth, command: SetClipAside | StopClip) -> None:
    match command:
        case SetClipAside(aside=aside):
            mouth.clip_speaker.set_aside(aside=aside)
        case StopClip():
            mouth.clip_speaker.stop()
            logger.info("clip stopped")
        case _:
            assert_never(command)


async def _await_confirmation(mouth: Mouth, emit: ObjectSendStream[Event], order: AwaitConfirmation) -> None:
    waited = max(0.0, order.until - mouth.clock())
    logger.info("asked whether to end the session: waiting %.0f s for the speaker's yes", waited)
    await mouth.sleep(waited)
    await emit.send(ConfirmationLasted(ticket=order.ticket))


async def _leave(mouth: Mouth, order: Leave) -> None:
    await mouth.sleep(max(0.0, order.until - mouth.clock()))
    if order.confirmed:
        logger.info("leaving: the speaker confirmed the end of the session")
        await mouth.assistant.end()
        return
    logger.info("leaving: the person asked to end the session")
    await mouth.assistant.close()


KEPT_BECAUSE: Final = {
    Kept.DECLINED: "the speaker did not confirm its end",
    Kept.EXPIRED: "no yes came in time to end it",
    Kept.REPLIED: "the assistant spoke again before the speaker confirmed its end",
}


async def _play_music(music: HoldMusic, scopes: list[anyio.CancelScope], *, task_status: TaskStatus[None]) -> None:
    with anyio.CancelScope() as scope:
        scopes.append(scope)
        task_status.started()
        await music()


async def _start_music(music: HoldMusic | None, scopes: list[anyio.CancelScope], tasks: TaskGroup) -> None:
    if music is not None:
        await tasks.start(_play_music, music, scopes)


def _stop_music(music: HoldMusic | None, scopes: list[anyio.CancelScope], name: str) -> None:
    if music is None or not scopes:
        return
    for scope in scopes:
        scope.cancel()
    scopes.clear()
    music.fade()
    logger.info("%s stopped", name)


async def _music(
    mouth: Mouth,
    shell: _Shell,
    tasks: TaskGroup,
    command: StartHoldMusic | StopHoldMusic | StartStartupMusic | StopStartupMusic,
) -> None:
    match command:
        case StartHoldMusic():
            await _start_music(mouth.hold_music, shell.scopes, tasks)
        case StopHoldMusic():
            _stop_music(mouth.hold_music, shell.scopes, "hold music")
        case StartStartupMusic():
            await _start_music(mouth.startup_music, shell.startup_scopes, tasks)
        case StopStartupMusic():
            _stop_music(mouth.startup_music, shell.startup_scopes, "startup music")
        case _:
            assert_never(command)


async def _later(
    mouth: Mouth,
    emit: ObjectSendStream[Event],
    command: AwaitSilence
    | AwaitHold
    | AwaitAnswer
    | AwaitExpiry
    | AwaitClipBack
    | AwaitConfirmation
    | Leave
    | WarnWorkRunning
    | HandOverTransport,
) -> None:
    match command:
        case HandOverTransport():
            await _hand_over(mouth, command)
        case AwaitConfirmation():
            await _await_confirmation(mouth, emit, command)
        case AwaitClipBack():
            await _await_clip_back(mouth, emit, command)
        case AwaitSilence():
            await _await_silence(mouth, emit, command)
        case AwaitHold():
            await _await_hold(mouth, emit, command)
        case AwaitAnswer():
            await _await_answer(mouth, emit, command)
        case AwaitExpiry():
            await _await_expiry(mouth, emit, command)
        case Leave():
            await _leave(mouth, command)
        case WarnWorkRunning():
            logger.info("work is running: the end of the session waits for a confirmation")
            await emit.send(Asked(sentences=mouth.work_running, ending=False))
        case _:
            assert_never(command)


def _voice(
    mouth: Mouth,
    emit: ObjectSendStream[Event],
    tasks: TaskGroup,
    shell: _Shell,
    command: Synthesize | CancelSynthesis | Play | StopPlaying | SetClipAside | StopClip,
) -> None:
    match command:
        case SetClipAside() | StopClip():
            _set_clip_aside(mouth, command)
        case Synthesize():
            _start_synthesis(mouth, emit, tasks, shell, command)
        case CancelSynthesis():
            _cancel_synthesis(shell, command)
        case Play(pcm=pcm, clip=True):
            mouth.clip_speaker.play(pcm)
        case Play(pcm=pcm):
            mouth.speaker.play(pcm)
        case StopPlaying(heard_at=heard_at):
            mouth.speaker.stop()
            logger.info(
                "interrupted, playback stopped %.0f ms after the voice was heard", (mouth.clock() - heard_at) * 1000
            )
        case _:
            assert_never(command)


def _cut_off(mouth: Mouth) -> None:
    mouth.speaker.drop()
    logger.info("cut off by a local program: everything the bridge played stopped")


def _refuse_tools(mouth: Mouth) -> None:
    mouth.refuse_tools()
    logger.info("cut off by a local program: tools refused until the next message")


async def _tell(mouth: Mouth, command: Tell) -> None:
    logger.info("telling the assistant of %s", command.news)
    await mouth.assistant.tell(told(command.news, mouth.news))


def _say_notification(mouth: Mouth, order: SayNotification) -> Interjected:
    logger.info("said the notification %r", order.sentence)
    at = mouth.clock()
    insisted = round(order.uninterruptible_for * mouth.rate) * SAMPLE_BYTES
    if order.pcm[:insisted]:
        mouth.speaker.play_uninterruptible(order.pcm[:insisted])
    if order.pcm[insisted:]:
        mouth.speaker.play(order.pcm[insisted:])
    return Interjected(duration=duration(order.pcm, mouth.rate), uninterruptible_for=order.uninterruptible_for, at=at)


async def _clip(
    mouth: Mouth,
    command: PlayAcknowledgement
    | Announce
    | WarnVoiceLost
    | SayNotification
    | SayVoiceStarting
    | SayVoiceFailed
    | ConfirmOrder
    | SayTransportChanged
    | SayTransportFailed
    | SayAgentFailed,
) -> Interjected | None:
    match command:
        case SayVoiceStarting() | SayVoiceFailed() | SayTransportChanged() | SayTransportFailed() | SayAgentFailed():
            return await _say_readiness(mouth, command)
        case PlayAcknowledgement():
            return _acknowledge(mouth, command)
        case Announce():
            return _announce(mouth, command)
        case WarnVoiceLost():
            return _warn_voice_lost(mouth)
        case SayNotification():
            return _say_notification(mouth, command)
        case ConfirmOrder():
            return _confirm_order(mouth, command)
        case _:
            assert_never(command)


def _switch_listening(mouth: Mouth, command: PauseListening | ResumeListening) -> None:
    match command:
        case PauseListening():
            mouth.listening.pause()
        case ResumeListening():
            mouth.listening.resume()
        case _:
            assert_never(command)


async def _hand_over(mouth: Mouth, order: HandOverTransport) -> None:
    logger.info("the transport is handed over once the voice under way ends, at %.2f s", order.until)
    await mouth.sleep(max(0.0, order.until - mouth.clock()))
    mouth.transport_handed_over()


def _say_notice(mouth: Mouth, order: SayTransportChanged | SayTransportFailed | SayAgentFailed) -> Interjected | None:
    match order:
        case SayTransportChanged():
            clip, said = mouth.transport_changed(), "the new transport is active"
        case SayTransportFailed():
            clip, said = mouth.transport_failed(), "the new transport failed and the old one is kept"
        case SayAgentFailed():
            clip, said = mouth.agent_failed(), "the agent could not start"
        case _:
            assert_never(order)
    if clip is None:
        logger.warning("%s, and no recorded notice says it yet", said)
        return None
    sentence, pcm = clip
    logger.info("%s, said with %r", said, sentence)
    return _interject(mouth, pcm)


async def _local(
    mouth: Mouth,
    command: CutOff
    | RefuseTools
    | StopRequestedMusic
    | Tell
    | Dropped
    | KeepSession
    | PauseListening
    | ResumeListening,
) -> None:
    match command:
        case PauseListening() | ResumeListening():
            _switch_listening(mouth, command)
        case Dropped():
            logger.info("dropped while the bridge takes nothing it hears")
        case KeepSession(kept=kept):
            logger.info("the session goes on: %s", KEPT_BECAUSE[kept])
        case CutOff():
            _cut_off(mouth)
        case RefuseTools():
            _refuse_tools(mouth)
        case StopRequestedMusic():
            _ = mouth.requested_music.stop()
        case Tell():
            await _tell(mouth, command)
        case _:
            assert_never(command)


def _rebuilt(rebuilds: MemoryObjectReceiveStream[Mouth]) -> tuple[Mouth, ...]:
    try:
        return (rebuilds.receive_nowait(), *_rebuilt(rebuilds))
    except anyio.WouldBlock, anyio.EndOfStream:
        return ()


async def _retire(voicings: _Voicings, retiring: Retiring) -> None:
    await voicings.all_ended()
    retiring()


def _take_rebuilt(mouth: Mouth, shell: _Shell, tasks: TaskGroup) -> Mouth:
    rebuilt = _rebuilt(shell.rebuilds)
    if not rebuilt:
        return mouth
    for each in rebuilt:
        _ = tasks.start_soon(_retire, shell.voicings, each.retiring)
    logger.info("the rebuilt voice and clips are taken between turns")
    return rebuilt[-1]


async def _execute(
    mouth: Mouth, emit: ObjectSendStream[Event], tasks: TaskGroup, shell: _Shell, command: Command
) -> Interjected | Mouth | None:
    match command:
        case Synthesize() | CancelSynthesis() | Play() | StopPlaying() | SetClipAside() | StopClip():
            _voice(mouth, emit, tasks, shell, command)
        case (
            AwaitSilence()
            | AwaitHold()
            | AwaitAnswer()
            | AwaitExpiry()
            | AwaitClipBack()
            | AwaitConfirmation()
            | Leave()
            | WarnWorkRunning()
            | HandOverTransport()
        ):
            _ = tasks.start_soon(_later, mouth, emit, command)
        case VoiceNotification():
            _ = tasks.start_soon(_voice_notification, mouth, emit, shell.voicings, command)
        case (
            PlayAcknowledgement()
            | Announce()
            | WarnVoiceLost()
            | SayNotification()
            | SayVoiceStarting()
            | SayVoiceFailed()
            | ConfirmOrder()
            | SayTransportChanged()
            | SayTransportFailed()
            | SayAgentFailed()
        ):
            return await _clip(mouth, command)
        case StartHoldMusic() | StopHoldMusic() | StartStartupMusic() | StopStartupMusic():
            await _music(mouth, shell, tasks, command)
        case Forward() | CancelTurn():
            await _reach(mouth, shell, command)
        case Acknowledge() | RunOrder():
            _ = tasks.start_soon(_aside, mouth, emit, command)
        case (
            CutOff()
            | RefuseTools()
            | StopRequestedMusic()
            | Tell()
            | Dropped()
            | KeepSession()
            | PauseListening()
            | ResumeListening()
        ):
            await _local(mouth, command)
        case TakeRebuilt():
            return _take_rebuilt(mouth, shell, tasks)
        case _:
            assert_never(command)
    return None


def _report(mouth: Mouth, reports: tuple[Report, ...]) -> None:
    for report in reports:
        mouth.telemetry(report)


def _observe(mouth: Mouth, shell: _Shell, item: Event | Command) -> None:
    shell.trace, reports = observe(shell.trace, mouth.clock(), item)
    _report(mouth, reports)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Ran:
    mouth: Mouth
    interjections: tuple[Event, ...]


async def _run(
    ran: _Ran,
    emit: ObjectSendStream[Event],
    tasks: TaskGroup,
    shell: _Shell,
    command: Command,
) -> _Ran:
    _observe(ran.mouth, shell, command)
    executed = await _execute(ran.mouth, emit, tasks, shell, command)
    match executed:
        case Interjected():
            return _Ran(mouth=ran.mouth, interjections=(*ran.interjections, executed))
        case Mouth():
            return _Ran(mouth=executed, interjections=ran.interjections)
        case None:
            return ran
        case _:
            assert_never(executed)


async def hold_conversation(
    mouth: Mouth,
    events: AsyncIterable[Event],
    emit: ObjectSendStream[Event],
    rebuilds: MemoryObjectReceiveStream[Mouth],
) -> None:
    state = new_conversation(
        voice_ready=mouth.voice_ready,
        unanswered=mouth.unanswered,
        settings=TurnSettings(
            end_of_turn=mouth.end_of_turn,
            hold_music_delay=mouth.hold_music_delay,
            unanswered_after=mouth.unanswered_after,
            answered_most_words=mouth.answered_most_words,
        ),
        ending=Ending(question=mouth.end_question, within=mouth.confirm_within),
    )
    shell = _Shell(rebuilds)
    ran = _Ran(mouth=mouth, interjections=())
    try:
        async with anyio.create_task_group() as tasks:
            async for event in events:
                pending: list[Event] = [event]
                while pending:
                    taken = pending.pop(0)
                    _observe(ran.mouth, shell, taken)
                    state, commands = step(state, taken)
                    ran.mouth.listening.await_yes(pending=awaits_yes(state))
                    ran = _Ran(mouth=ran.mouth, interjections=())
                    for command in commands:
                        ran = await _run(ran, emit, tasks, shell, command)
                    pending.extend(ran.interjections)
            tasks.cancel_scope.cancel()
    finally:
        _report(ran.mouth, close(shell.trace))
