from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING, Final, assert_never

from aican.features.conversation.domain.end_of_turn import EndOfTurn, silence_before_the_end

if TYPE_CHECKING:
    from datetime import datetime

ANNOUNCED_FROM: Final = 2
NONE_AT_WORK: Final = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class Recording:
    name: str
    path: str


type Said = str | Recording


@dataclass(frozen=True, slots=True, kw_only=True)
class Asked:
    sentences: tuple[Said, ...]
    ending: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Voiced:
    ticket: int
    pcm: bytes
    duration: float
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Synthesized:
    ticket: int
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class SynthesisFailed:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceDetected:
    at: float


class Ordering(Enum):
    NAMED = "named"
    UNNAMED = "unnamed"
    RESUME = "resume"


@dataclass(frozen=True, slots=True, kw_only=True)
class Transcribed:
    text: str
    at: float
    noise: bool
    stops: bool
    answered: bool
    approving: bool
    confirming: bool
    ordered: Ordering | None


@dataclass(frozen=True, slots=True, kw_only=True)
class PauseAsked:
    spoken: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ResumeAsked:
    spoken: bool
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class SoundDismissed:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class SpeechStarted:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class SpeechEnded:
    at: float
    turn_probability: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class PlaybackPaused:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class PlaybackResumed:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class SilenceLasted:
    ticket: int
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class HoldLasted:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class AnswerLasted:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfirmationLasted:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class AcknowledgementReady:
    ticket: int
    words: str
    sentence: str
    pcm: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class AcknowledgementMissed:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class AssistantBusy:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class AssistantIdle:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnOver:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class ClipBackDue:
    ticket: int
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class ClipStopAsked:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentsChanged:
    at_work: int
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Interjected:
    duration: float
    uninterruptible_for: float
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class CutAsked:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class LeaveAsked:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationAsked:
    sentence: str
    kind: str
    expires_after: float
    uninterruptible_for: float


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationVoiced:
    ticket: int
    pcm: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationUnvoiced:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationExpired:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnSettings:
    end_of_turn: EndOfTurn
    hold_music_delay: float
    unanswered_after: float
    answered_most_words: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Reconfigured:
    settings: TurnSettings


@dataclass(frozen=True, slots=True, kw_only=True)
class Rebuilt:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderFailed:
    text: str
    reason: str
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderDone:
    order: str | None
    channel: str | None
    at_limit: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderRan:
    text: str
    done: OrderDone
    at: float
    ran_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceLoading:
    said: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceReady:
    sentences: tuple[Said, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceFailed:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentFailed:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class ConversationEnded:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class TransportSwitchAsked:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class TransportSwitched:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class TransportKept:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class TransportLost:
    pass


type Event = (
    Asked
    | Voiced
    | Synthesized
    | SynthesisFailed
    | VoiceDetected
    | Transcribed
    | PauseAsked
    | ResumeAsked
    | SoundDismissed
    | SpeechStarted
    | SpeechEnded
    | PlaybackPaused
    | PlaybackResumed
    | SilenceLasted
    | HoldLasted
    | AnswerLasted
    | ConfirmationLasted
    | AssistantBusy
    | AssistantIdle
    | TurnOver
    | ClipBackDue
    | ClipStopAsked
    | AgentsChanged
    | Interjected
    | CutAsked
    | LeaveAsked
    | NotificationAsked
    | NotificationVoiced
    | NotificationUnvoiced
    | NotificationExpired
    | Reconfigured
    | Rebuilt
    | OrderFailed
    | OrderRan
    | VoiceLoading
    | VoiceReady
    | VoiceFailed
    | AgentFailed
    | ConversationEnded
    | AcknowledgementReady
    | AcknowledgementMissed
    | TransportSwitchAsked
    | TransportSwitched
    | TransportKept
    | TransportLost
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Synthesize:
    ticket: int
    sentence: Said


@dataclass(frozen=True, slots=True, kw_only=True)
class CancelSynthesis:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Play:
    pcm: bytes
    clip: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class StopPlaying:
    heard_at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class RanOrder:
    text: str
    at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class Forward:
    text: str
    interrupted: bool
    pieces: int
    failure: str | None
    ran: tuple[RanOrder, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RunOrder:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfirmOrder:
    done: OrderDone


@dataclass(frozen=True, slots=True, kw_only=True)
class Acknowledge:
    ticket: int
    words: str


@dataclass(frozen=True, slots=True, kw_only=True)
class CancelTurn:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayAcknowledgement:
    sentence: str
    words: str
    pcm: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitSilence:
    ticket: int
    until: float | None
    lasting: float


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitHold:
    ticket: int
    after: float


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitAnswer:
    ticket: int
    after: float


@dataclass(frozen=True, slots=True, kw_only=True)
class StartHoldMusic:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class StopHoldMusic:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitConfirmation:
    ticket: int
    until: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Leave:
    until: float
    confirmed: bool


class Kept(Enum):
    DECLINED = "declined"
    EXPIRED = "expired"
    REPLIED = "replied"


@dataclass(frozen=True, slots=True, kw_only=True)
class KeepSession:
    kept: Kept


@dataclass(frozen=True, slots=True, kw_only=True)
class Confirmation:
    awaited: int | None
    lapsed: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Announce:
    at_work: int


@dataclass(frozen=True, slots=True, kw_only=True)
class WarnVoiceLost:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class WarnWorkRunning:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class CutOff:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class RefuseTools:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class BridgeCut:
    talking: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationSaid:
    kind: str


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationMissed:
    kind: str


@dataclass(frozen=True, slots=True, kw_only=True)
class EndingHeld:
    pass


type News = BridgeCut | NotificationSaid | NotificationMissed | EndingHeld


@dataclass(frozen=True, slots=True, kw_only=True)
class Tell:
    news: News


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceNotification:
    ticket: int
    sentence: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitExpiry:
    ticket: int
    after: float


@dataclass(frozen=True, slots=True, kw_only=True)
class SayNotification:
    sentence: str
    pcm: bytes
    uninterruptible_for: float


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeRebuilt:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Dropped:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class SayVoiceStarting:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class SayVoiceFailed:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class SayAgentFailed:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class StartStartupMusic:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class StopStartupMusic:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class PauseListening:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class ResumeListening:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class SetClipAside:
    aside: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class StopClip:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class StopRequestedMusic:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitClipBack:
    ticket: int
    until: float


@dataclass(frozen=True, slots=True, kw_only=True)
class HandOverTransport:
    until: float


@dataclass(frozen=True, slots=True, kw_only=True)
class SayTransportChanged:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class SayTransportFailed:
    pass


type Command = (
    Synthesize
    | CancelSynthesis
    | Play
    | StopPlaying
    | Forward
    | RunOrder
    | ConfirmOrder
    | Acknowledge
    | PlayAcknowledgement
    | CancelTurn
    | AwaitSilence
    | AwaitHold
    | AwaitAnswer
    | StartHoldMusic
    | StopHoldMusic
    | AwaitConfirmation
    | Leave
    | KeepSession
    | Announce
    | WarnVoiceLost
    | WarnWorkRunning
    | CutOff
    | RefuseTools
    | Tell
    | VoiceNotification
    | AwaitExpiry
    | SayNotification
    | TakeRebuilt
    | Dropped
    | SayVoiceStarting
    | SayVoiceFailed
    | SayAgentFailed
    | StartStartupMusic
    | StopStartupMusic
    | PauseListening
    | ResumeListening
    | SetClipAside
    | StopClip
    | StopRequestedMusic
    | AwaitClipBack
    | HandOverTransport
    | SayTransportChanged
    | SayTransportFailed
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Synthesis:
    ticket: int
    sentence: Said
    ends_at: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Scheduled:
    sentence: Said
    ends_at: float

    def plays_at(self, at: float) -> bool:
        return self.ends_at > at


@dataclass(frozen=True, slots=True, kw_only=True)
class Notification:
    ticket: int
    sentence: str
    kind: str
    uninterruptible_for: float


@dataclass(frozen=True, slots=True, kw_only=True)
class VoicedNotification:
    ticket: int
    sentence: str
    kind: str
    uninterruptible_for: float
    pcm: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class Streaming:
    ticket: int
    sentence: Said
    ends_at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Acknowledgement:
    played: PlayAcknowledgement
    ends_at: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Paused:
    sentences: tuple[Said, ...]
    acknowledgement: PlayAcknowledgement | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Aside:
    since: float
    playing: tuple[Scheduled, ...]
    streaming: Streaming | None
    waiting: tuple[Said, ...]
    answering: bool
    coming_back: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Uninterruptible:
    lasting: float
    until: float


class Switching(Enum):
    ASKED = "asked"
    HANDED_OVER = "handed_over"
    RECOVERING = "recovering"


@dataclass(frozen=True, slots=True, kw_only=True)
class Conversation:
    waiting: tuple[Said, ...]
    synthesizing: Synthesis | None
    playing: tuple[Scheduled, ...]
    paused: Paused | None
    interrupted: bool
    hearing: bool
    next_ticket: int
    heard: tuple[str, ...]
    answered: bool
    settling: int | None
    utterances: int
    reply_heard: bool
    voice_ended_at: float | None
    turn_probability: float | None
    acknowledged: bool
    awaiting_acknowledgement: int | None
    next_acknowledgement: int
    acknowledgement: Acknowledgement | None
    closing: bool
    replied: bool
    discarding: bool
    next_silence: int
    awaiting_hold: int | None
    holding: bool
    working: bool
    at_work: int
    work_ended: bool
    confirming: bool
    heard_from_claude_code: bool
    awaiting_answer: int | None
    ending: bool
    confirmation: Confirmation | None
    end_question: tuple[Said, ...]
    confirm_within: float
    announcing: Announce | None
    voice_lost: bool
    end_of_turn: EndOfTurn
    hold_music_delay: float
    unanswered: tuple[Said, ...]
    unanswered_after: float
    answered_most_words: int
    interjected_until: float
    uninterruptible: tuple[Uninterruptible, ...]
    notifications: tuple[Notification | VoicedNotification, ...]
    next_notification: int
    rebuilt: bool
    ordering: bool
    untold: tuple[RanOrder, ...]
    failures: tuple[Forward, ...]
    held_since: float | None
    voice_ready: bool
    loading: bool
    listening_paused: bool
    hung_up: bool
    aside: Aside | None
    switching: Switching | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Ending:
    question: tuple[Said, ...]
    within: float


def new_conversation(
    *,
    voice_ready: bool,
    unanswered: tuple[Said, ...],
    settings: TurnSettings,
    ending: Ending,
) -> Conversation:
    return Conversation(
        waiting=(),
        synthesizing=None,
        playing=(),
        paused=None,
        interrupted=False,
        hearing=False,
        next_ticket=0,
        heard=(),
        answered=False,
        settling=None,
        utterances=0,
        reply_heard=False,
        voice_ended_at=None,
        turn_probability=None,
        acknowledged=False,
        awaiting_acknowledgement=None,
        next_acknowledgement=0,
        acknowledgement=None,
        closing=False,
        replied=False,
        discarding=False,
        next_silence=0,
        awaiting_hold=None,
        holding=False,
        working=False,
        at_work=NONE_AT_WORK,
        work_ended=False,
        confirming=False,
        heard_from_claude_code=False,
        awaiting_answer=None,
        ending=False,
        confirmation=None,
        end_question=ending.question,
        confirm_within=ending.within,
        announcing=None,
        voice_lost=False,
        end_of_turn=settings.end_of_turn,
        hold_music_delay=settings.hold_music_delay,
        unanswered=unanswered,
        unanswered_after=settings.unanswered_after,
        answered_most_words=settings.answered_most_words,
        interjected_until=0.0,
        uninterruptible=(),
        notifications=(),
        next_notification=0,
        rebuilt=False,
        ordering=False,
        untold=(),
        failures=(),
        held_since=None,
        voice_ready=voice_ready,
        loading=False,
        listening_paused=False,
        hung_up=False,
        aside=None,
        switching=None,
    )


type Step = tuple[Conversation, tuple[Command, ...]]


def unspoken(state: Conversation) -> tuple[Said, ...]:
    current = (state.synthesizing.sentence,) if state.synthesizing else ()
    return (*current, *state.waiting)


def _played_until(state: Conversation, at: float) -> float:
    return at if state.held_since is None else min(at, state.held_since)


def is_talking(state: Conversation, at: float) -> bool:
    return bool(unspoken(state)) or any(scheduled.plays_at(_played_until(state, at)) for scheduled in state.playing)


def _heard_until(state: Conversation, at: float) -> float:
    return max((at, state.interjected_until, *(scheduled.ends_at for scheduled in state.playing)))


def _uninterruptible_for(state: Conversation, at: float) -> float:
    played = _played_until(state, at)
    return sum(min(phrase.lasting, max(0.0, phrase.until - played)) for phrase in state.uninterruptible)


def _left_by_a_cut(state: Conversation, at: float) -> tuple[Uninterruptible, ...]:
    lasting = _uninterruptible_for(state, at)
    return (Uninterruptible(lasting=lasting, until=_played_until(state, at) + lasting),) if lasting else ()


def _silent_after_a_cut(state: Conversation, at: float) -> float:
    return max(at, _played_until(state, at) + _uninterruptible_for(state, at))


def _sounds(state: Conversation, at: float) -> bool:
    streaming = state.synthesizing is not None and state.synthesizing.ends_at is not None
    return streaming or any(scheduled.plays_at(_played_until(state, at)) for scheduled in state.playing)


def _scheduled(state: Conversation) -> tuple[Scheduled, ...]:
    synthesis = state.synthesizing
    if synthesis is None or synthesis.ends_at is None:
        return state.playing
    return (*state.playing, Scheduled(sentence=synthesis.sentence, ends_at=synthesis.ends_at))


def _clip_sounds(state: Conversation, at: float) -> bool:
    until = _played_until(state, at)
    sounding = next((scheduled.sentence for scheduled in _scheduled(state) if scheduled.plays_at(until)), None)
    return isinstance(sounding, Recording)


def _cuts_reply(state: Conversation, at: float) -> bool:
    if _clip_sounds(state, at):
        return False
    return state.reply_heard and is_talking(state, at) and (_sounds(state, at) or not state.hearing)


def _stop_holding(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if not state.holding:
        return state, commands
    return replace(state, holding=False), (StopHoldMusic(), *commands)


def _busy(state: Conversation) -> bool:
    return state.working or state.at_work > 0


def _quit_holding(state: Conversation) -> Step:
    if _busy(state):
        return state, ()
    return _stop_holding(replace(state, awaiting_hold=None), commands=())


def _await_hold(state: Conversation, commands: tuple[Command, ...], after: float) -> Step:
    if state.listening_paused or not _busy(state):
        return state, commands
    ticket = state.next_silence
    awaiting = replace(state, awaiting_hold=ticket, next_silence=ticket + 1)
    return awaiting, (*commands, AwaitHold(ticket=ticket, after=after + state.hold_music_delay))


def _await_hold_after_voice(state: Conversation, commands: tuple[Command, ...], at: float) -> Step:
    if unspoken(state):
        return state, commands
    return _await_hold(state, commands, after=_heard_until(state, at) - at)


def _hold(state: Conversation, ticket: int) -> Step:
    if state.awaiting_hold != ticket:
        return state, ()
    waited = replace(state, awaiting_hold=None)
    if state.holding or not state.voice_ready:
        return waited, ()
    if state.hearing or state.utterances:
        return _await_hold(waited, (), after=0.0)
    return replace(waited, holding=True), (StartHoldMusic(),)


def _await_answer(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if state.heard_from_claude_code or not state.unanswered:
        return state, commands
    ticket = state.next_silence
    awaiting = replace(state, awaiting_answer=ticket, next_silence=ticket + 1)
    return awaiting, (*commands, AwaitAnswer(ticket=ticket, after=state.unanswered_after))


def _unanswered(state: Conversation, ticket: int) -> Step:
    if state.awaiting_answer != ticket or state.heard_from_claude_code:
        return state, ()
    told = replace(state, working=False, awaiting_hold=None, waiting=(*state.waiting, *state.unanswered))
    return _synthesize_next(_answering(told, answering=False), commands=())


def _is_quiet(state: Conversation) -> bool:
    return not (state.hearing or state.utterances or state.ending or unspoken(state))


def _is_free(state: Conversation) -> bool:
    return (
        _is_quiet(state)
        and not state.listening_paused
        and state.switching is None
        and state.awaiting_acknowledgement is None
    )


def _announce_agents(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if state.announcing is None or not _is_free(state):
        return state, commands
    return replace(state, announcing=None), (*commands, state.announcing)


def _voiced(state: Conversation) -> tuple[VoicedNotification, ...]:
    return tuple(each for each in state.notifications if isinstance(each, VoicedNotification))


def _notify(state: Conversation, commands: tuple[Command, ...]) -> Step:
    ready = _voiced(state)
    if not ready or not _is_free(state):
        return state, commands
    left = tuple(each for each in state.notifications if not isinstance(each, VoicedNotification))
    notified = replace(state, notifications=left)
    said = tuple(
        command
        for each in ready
        for command in (
            SayNotification(sentence=each.sentence, pcm=each.pcm, uninterruptible_for=each.uninterruptible_for),
            Tell(news=NotificationSaid(kind=each.kind)),
        )
    )
    return notified, (*commands, *said)


def _announce(state: Conversation, commands: tuple[Command, ...]) -> Step:
    return _notify(*_announce_agents(state, commands))


def _synthesize_next(state: Conversation, commands: tuple[Command, ...]) -> Step:
    held = state.hearing or state.listening_paused or state.switching is not None
    if held or state.synthesizing is not None or not state.waiting:
        return _announce(state, commands)
    synthesis = Synthesis(ticket=state.next_ticket, sentence=state.waiting[0], ends_at=None)
    started = replace(state, waiting=state.waiting[1:], synthesizing=synthesis, next_ticket=synthesis.ticket + 1)
    return started, (*commands, Synthesize(ticket=synthesis.ticket, sentence=synthesis.sentence))


def _cancelled(state: Conversation) -> tuple[Command, ...]:
    if state.synthesizing is None:
        return ()
    return (CancelSynthesis(ticket=state.synthesizing.ticket),)


def _start_playing(state: Conversation, synthesis: Synthesis, event: Voiced) -> Step:
    if state.hearing:
        return replace(state, synthesizing=None, waiting=(synthesis.sentence, *state.waiting)), _cancelled(state)
    last_end = _heard_until(state, event.at)
    still_playing = tuple(each for each in state.playing if each.plays_at(_played_until(state, event.at)))
    started = replace(synthesis, ends_at=last_end + event.duration)
    playing = replace(state, synthesizing=started, playing=still_playing, reply_heard=True)
    return playing, (Play(pcm=event.pcm, clip=isinstance(synthesis.sentence, Recording)),)


def _play(state: Conversation, event: Voiced) -> Step:
    synthesis = state.synthesizing
    if synthesis is None or synthesis.ticket != event.ticket:
        return state, ()
    voiced = replace(state, voice_lost=False)
    if synthesis.ends_at is None:
        return _start_playing(voiced, synthesis, event)
    longer = replace(synthesis, ends_at=max(event.at, synthesis.ends_at) + event.duration)
    return replace(voiced, synthesizing=longer), (Play(pcm=event.pcm, clip=isinstance(synthesis.sentence, Recording)),)


def _played(state: Conversation, synthesis: Synthesis) -> tuple[Scheduled, ...]:
    if synthesis.ends_at is None:
        return state.playing
    return (*state.playing, Scheduled(sentence=synthesis.sentence, ends_at=synthesis.ends_at))


ASKING: Final = Confirmation(awaited=None, lapsed=False)


def _closing(state: Conversation) -> bool:
    return state.ending or state.confirmation == ASKING


def _awaited(state: Conversation) -> int | None:
    return None if state.confirmation is None else state.confirmation.awaited


def awaits_yes(state: Conversation) -> bool:
    return _awaited(state) is not None


def _await_confirmation(state: Conversation, commands: tuple[Command, ...], until: float) -> Step:
    ticket = state.next_silence
    awaiting = replace(state, confirmation=Confirmation(awaited=ticket, lapsed=False), next_silence=ticket + 1)
    return awaiting, (*commands, AwaitConfirmation(ticket=ticket, until=until + state.confirm_within))


def _ask_to_end(state: Conversation, commands: tuple[Command, ...], until: float) -> Step:
    asking = replace(state, ending=False, confirmation=ASKING, waiting=state.end_question)
    asked, more = _synthesize_next(asking, commands)
    if unspoken(asked):
        return asked, more
    return _await_confirmation(asked, more, until)


def _close(state: Conversation, commands: tuple[Command, ...], until: float) -> Step:
    if state.ending:
        return _ask_to_end(state, commands, until)
    return _await_confirmation(state, commands, until)


def _keep_session(state: Conversation, kept: Kept) -> Step:
    if state.confirmation is None:
        return state, ()
    return replace(state, confirmation=None), (KeepSession(kept=kept),)


def _expire(state: Conversation, ticket: int) -> Step:
    if _awaited(state) != ticket:
        return state, ()
    if state.utterances > 0:
        return replace(state, confirmation=Confirmation(awaited=ticket, lapsed=True)), ()
    return _await_hold(*_keep_session(state, Kept.EXPIRED), after=0.0)


def _lapsed(state: Conversation) -> bool:
    return state.confirmation is not None and state.confirmation.lapsed and state.utterances == 0


def _expire_once_heard(taken: Step) -> Step:
    state, commands = taken
    if not _lapsed(state):
        return taken
    kept, more = _keep_session(state, Kept.EXPIRED)
    return _await_hold(kept, (*commands, *more), after=0.0)


def _leave_on_yes(state: Conversation, event: Transcribed) -> Step:
    left = replace(_transcribed(state), confirmation=None)
    return left, (Leave(until=event.at, confirmed=True),)


def _finish(state: Conversation, event: Synthesized) -> Step:
    synthesis = state.synthesizing
    if synthesis is None or synthesis.ticket != event.ticket:
        return state, ()
    if synthesis.ends_at is None:
        return _skip(state, event.ticket)
    voiced, commands = _synthesize_next(
        replace(state, synthesizing=None, playing=_played(state, synthesis)), commands=()
    )
    if unspoken(voiced):
        return voiced, commands
    if _closing(voiced):
        return _close(voiced, commands, synthesis.ends_at)
    return _await_hold(voiced, commands, after=synthesis.ends_at - event.at)


def _skip(state: Conversation, ticket: int) -> Step:
    synthesis = state.synthesizing
    if synthesis is None or synthesis.ticket != ticket:
        return state, ()
    return _close_once_all_is_said(
        *_synthesize_next(replace(state, synthesizing=None, playing=_played(state, synthesis)), commands=())
    )


def _close_once_all_is_said(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if unspoken(state) or not _closing(state):
        return state, commands
    until = max((scheduled.ends_at for scheduled in state.playing), default=0.0)
    return _close(state, commands, until)


def _fail(state: Conversation, ticket: int) -> Step:
    synthesis = state.synthesizing
    if state.voice_lost or synthesis is None or synthesis.ticket != ticket:
        return _skip(state, ticket)
    lost, commands = _skip(replace(state, voice_lost=True), ticket)
    return lost, (WarnVoiceLost(), *commands)


def _clip_index(state: Conversation, at: float) -> int:
    until = _played_until(state, at)
    return next(
        (
            index
            for index, each in enumerate(state.playing)
            if isinstance(each.sentence, Recording) and each.plays_at(until)
        ),
        len(state.playing),
    )


def _streaming(synthesis: Synthesis | None) -> Streaming | None:
    if synthesis is None or synthesis.ends_at is None:
        return None
    return Streaming(ticket=synthesis.ticket, sentence=synthesis.sentence, ends_at=synthesis.ends_at)


def _set_aside(state: Conversation, at: float) -> Step:
    index = _clip_index(state, at)
    synthesis = state.synthesizing
    restarted = (synthesis.sentence,) if synthesis is not None and synthesis.ends_at is None else ()
    aside = Aside(
        since=at if state.held_since is None else state.held_since,
        playing=state.playing[index:],
        streaming=_streaming(synthesis),
        waiting=(*restarted, *state.waiting),
        answering=False,
        coming_back=None,
    )
    set_aside = replace(
        state,
        playing=state.playing[:index],
        synthesizing=None,
        waiting=(),
        held_since=None,
        aside=aside,
        hearing=True,
        awaiting_hold=None,
    )
    return set_aside, (*(_cancelled(state) if restarted else ()), SetClipAside(aside=True))


def _sounding_acknowledgement(state: Conversation, at: float) -> PlayAcknowledgement | None:
    acknowledgement = state.acknowledgement
    if acknowledgement is None:
        return None
    ends_at = acknowledgement.ends_at
    if ends_at is not None and not at < ends_at <= state.interjected_until:
        return None
    return acknowledgement.played


def _paused(state: Conversation, stopped: tuple[Said, ...], at: float) -> Paused:
    return Paused(sentences=stopped, acknowledgement=_sounding_acknowledgement(state, at))


def _interrupt(state: Conversation, at: float) -> Step:
    if state.aside is None and _clip_sounds(state, at):
        return _set_aside(state, at)
    if not _cuts_reply(state, at):
        return replace(state, hearing=True, awaiting_hold=None), ()
    unfinished = tuple(scheduled.sentence for scheduled in state.playing if scheduled.plays_at(at))
    stopped = (*unfinished, *unspoken(state))
    silenced = replace(
        state,
        waiting=(),
        synthesizing=None,
        playing=(),
        interrupted=True,
        hearing=True,
        awaiting_hold=None,
        interjected_until=_silent_after_a_cut(state, at),
        uninterruptible=_left_by_a_cut(state, at),
    )
    return replace(silenced, paused=_paused(state, stopped, at)), (
        *_cancelled(state),
        StopPlaying(heard_at=at),
    )


def _replay(state: Conversation, acknowledgement: PlayAcknowledgement | None) -> Step:
    if acknowledgement is None:
        return state, ()
    replayed = replace(state, acknowledgement=Acknowledgement(played=acknowledgement, ends_at=None))
    return replayed, (acknowledgement,)


def _resume(state: Conversation) -> Step:
    heard = replace(state, hearing=False)
    paused = heard.paused
    if paused is None:
        return _synthesize_next(heard, commands=())
    resumed = replace(heard, waiting=(*paused.sentences, *heard.waiting), paused=None, interrupted=False)
    return _synthesize_next(*_replay(resumed, paused.acknowledgement))


def _settle(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if state.utterances > 0:
        return state, commands
    ticket = state.next_silence
    silence = silence_before_the_end(state.end_of_turn, state.heard[-1], state.turn_probability)
    return replace(state, settling=ticket, next_silence=ticket + 1), (
        *commands,
        AwaitSilence(
            ticket=ticket,
            until=None if state.voice_ended_at is None else state.voice_ended_at + silence,
            lasting=silence,
        ),
    )


def _transcribed(state: Conversation) -> Conversation:
    return replace(state, utterances=max(0, state.utterances - 1))


def _ordered(event: Transcribed) -> bool:
    return event.ordered is Ordering.NAMED or (event.ordered is Ordering.UNNAMED and not event.stops)


def _cuts(state: Conversation, event: Transcribed) -> bool:
    if _ordered(event):
        return False
    if event.stops:
        return is_talking(state, event.at) or state.aside is not None
    return not event.approving and _cuts_reply(state, event.at)


def _aside_dropped(state: Conversation) -> tuple[Command, ...]:
    aside = state.aside
    if aside is None:
        return ()
    streaming = () if aside.streaming is None else (CancelSynthesis(ticket=aside.streaming.ticket),)
    return (*streaming, StopClip())


def _cut(state: Conversation, event: Transcribed) -> Step:
    if _cuts(state, event):
        silenced = replace(
            state,
            waiting=(),
            synthesizing=None,
            playing=(),
            interrupted=True,
            interjected_until=_silent_after_a_cut(state, event.at),
            uninterruptible=_left_by_a_cut(state, event.at),
            aside=None,
        )
        return silenced, (*_cancelled(state), *_aside_dropped(state), StopPlaying(heard_at=event.at))
    silent = _silent_after_a_cut(state, event.at)
    if event.approving or _ordered(event) or _clip_sounds(state, event.at) or state.interjected_until <= silent:
        return state, ()
    left = _left_by_a_cut(state, event.at)
    return replace(state, interjected_until=silent, uninterruptible=left), (StopPlaying(heard_at=event.at),)


def _hear(state: Conversation, event: Transcribed) -> Step:
    declined, kept = _keep_session(state, Kept.DECLINED)
    cut, commands = _cut(declined, event)
    heard = replace(
        _transcribed(cut),
        heard=(*cut.heard, event.text),
        ordering=_ordered(event) and not cut.heard,
        answered=event.answered and _words_in(event.text) <= state.answered_most_words,
        paused=None,
        hearing=True,
        ending=False,
        awaiting_acknowledgement=None,
    )
    stopped = (StopRequestedMusic(),) if event.stops and not _ordered(event) else ()
    return _settle(heard, (*kept, *commands, *stopped))


def _take(state: Conversation, event: Transcribed) -> Step:
    if event.noise:
        return _noise(state)
    if event.confirming and _awaited(state) is not None:
        return _leave_on_yes(state, event)
    return _hear(state, event)


def _words_in(text: str) -> int:
    return sum(1 for token in text.split() if any(character.isalnum() for character in token))


def _noise(state: Conversation) -> Step:
    if not state.heard:
        return _resume(_transcribed(state))
    return _settle(_transcribed(state), commands=())


def _dismiss(state: Conversation) -> Step:
    if not state.heard:
        return _announce(_transcribed(state), commands=())
    return _settle(_transcribed(state), commands=())


def _run_order(state: Conversation) -> Step:
    (text,) = state.heard
    ran = replace(state, heard=(), settling=None, interrupted=False, hearing=False, ordering=False)
    return _synthesize_next(ran, (RunOrder(text=text),))


def _failure(state: Conversation, event: OrderFailed) -> Forward:
    return Forward(text=event.text, interrupted=False, pieces=1, failure=event.reason, ran=state.untold)


def _order_failed(state: Conversation, event: OrderFailed) -> Step:
    told = _synthesize_next(replace(state, working=True, untold=()), (_failure(state, event),))
    return _await_answer(*_await_hold_after_voice(*told, event.at))


def _keep_failure(state: Conversation, event: OrderFailed) -> Step:
    return replace(state, failures=(*state.failures, _failure(state, event)), untold=()), ()


def _forward_failures(state: Conversation) -> Step:
    if not state.failures:
        return state, ()
    return _await_answer(replace(state, failures=(), working=True), state.failures)


def _answering(state: Conversation, *, answering: bool) -> Conversation:
    if state.aside is None:
        return state
    return replace(state, aside=replace(state.aside, answering=answering))


def _forward(state: Conversation, ticket: int, at: float) -> Step:
    if state.settling != ticket:
        return state, ()
    if state.ordering:
        return _run_order(state)
    if state.switching is not None:
        return replace(state, settling=None, hearing=False), ()
    acknowledging = not state.acknowledged and not is_talking(state, at)
    answered = acknowledging and state.answered and not state.interrupted and len(state.heard) == 1
    text = " ".join(state.heard)
    forward = Forward(
        text=text,
        interrupted=state.interrupted,
        pieces=len(state.heard),
        failure=None,
        ran=() if answered else state.untold,
    )
    forwarded = replace(
        state,
        heard=(),
        settling=None,
        interrupted=False,
        hearing=False,
        reply_heard=False,
        acknowledged=state.acknowledged or acknowledging,
        working=state.working or not answered,
        closing=answered and not state.working,
        replied=False,
        untold=state.untold if answered else (),
    )
    asked, commands = _acknowledge(forwarded, (forward,), words=text) if acknowledging else (forwarded, (forward,))
    answering = _answering(asked, answering=not answered)
    return _await_answer(*_await_hold_after_voice(*_synthesize_next(answering, commands), at))


def _acknowledge(state: Conversation, commands: tuple[Command, ...], *, words: str) -> Step:
    ticket = state.next_acknowledgement
    asked = replace(state, awaiting_acknowledgement=ticket, next_acknowledgement=ticket + 1)
    return asked, (*commands, Acknowledge(ticket=ticket, words=words))


def _acknowledgement_ready(state: Conversation, event: AcknowledgementReady) -> Step:
    if state.awaiting_acknowledgement != event.ticket:
        return state, ()
    waited = replace(state, awaiting_acknowledgement=None)
    if state.reply_heard:
        return _announce(waited, commands=())
    played = PlayAcknowledgement(sentence=event.sentence, words=event.words, pcm=event.pcm)
    sounding = replace(waited, acknowledgement=Acknowledgement(played=played, ends_at=None))
    if state.closing and not state.replied:
        return _announce(replace(sounding, acknowledged=False, discarding=True), (played, CancelTurn()))
    return _announce(sounding, (played,))


def _acknowledgement_missed(state: Conversation, event: AcknowledgementMissed) -> Step:
    if state.awaiting_acknowledgement != event.ticket:
        return state, ()
    return _announce(replace(state, awaiting_acknowledgement=None), commands=())


def _on_acknowledgement(state: Conversation, event: AcknowledgementReady | AcknowledgementMissed) -> Step:
    match event:
        case AcknowledgementReady():
            return _acknowledgement_ready(state, event)
        case AcknowledgementMissed():
            return _acknowledgement_missed(state, event)
        case _:
            assert_never(event)


def _aside_stream(state: Conversation, event: Voiced | Synthesized | SynthesisFailed) -> tuple[Aside, Streaming] | None:
    aside = state.aside
    if aside is None or aside.streaming is None or aside.streaming.ticket != event.ticket:
        return None
    return aside, aside.streaming


def _aside_voiced(
    aside: Aside, streaming: Streaming, event: Voiced | Synthesized | SynthesisFailed
) -> tuple[Aside, tuple[Command, ...]]:
    match event:
        case Voiced(pcm=pcm, duration=duration):
            longer = replace(streaming, ends_at=streaming.ends_at + duration)
            return replace(aside, streaming=longer), (Play(pcm=pcm, clip=isinstance(streaming.sentence, Recording)),)
        case Synthesized():
            ended = Scheduled(sentence=streaming.sentence, ends_at=streaming.ends_at)
            return replace(aside, streaming=None, playing=(*aside.playing, ended)), ()
        case SynthesisFailed():
            return replace(aside, streaming=None), ()
        case _:
            assert_never(event)


def _on_aside(state: Conversation, event: Voiced | Synthesized | SynthesisFailed) -> Step | None:
    streamed = _aside_stream(state, event)
    if streamed is None:
        return None
    moved, commands = _aside_voiced(*streamed, event)
    return replace(state, aside=moved), commands


def _hold_the_end(state: Conversation) -> Step:
    return replace(state, confirming=True), (WarnWorkRunning(), Tell(news=EndingHeld()))


def _leave(state: Conversation, at: float) -> Step:
    if _busy(state) and state.voice_ready and not state.confirming:
        return _hold_the_end(state)
    return state, (Leave(until=at, confirmed=False),)


def _asked(state: Conversation, event: Asked) -> Step:
    if state.discarding:
        return state, ()
    if event.ending and state.at_work > 0 and not state.confirming:
        return _hold_the_end(state)
    kept, commands = _keep_session(state, Kept.REPLIED)
    return _close_once_all_is_said(
        *_synthesize_next(
            replace(
                _work_answered(kept),
                waiting=(*kept.waiting, *event.sentences),
                acknowledged=False,
                awaiting_hold=None,
                ending=event.ending,
                replied=True,
            ),
            commands,
        )
    )


def _on_claude(state: Conversation, event: Asked | Voiced | Synthesized | SynthesisFailed) -> Step:
    aside = None if isinstance(event, Asked) else _on_aside(state, event)
    if aside is not None:
        return aside
    match event:
        case Asked():
            return _asked(state, event)
        case Voiced():
            return _play(state, event)
        case Synthesized():
            return _finish(state, event)
        case SynthesisFailed(ticket=ticket):
            return _fail(state, ticket)
        case _:
            assert_never(event)


def _on_speaker(
    state: Conversation, event: VoiceDetected | Transcribed | SoundDismissed | SpeechStarted | SpeechEnded
) -> Step:
    match event:
        case VoiceDetected(at=at):
            return _interrupt(state, at)
        case Transcribed():
            return _expire_once_heard(_take(state, event))
        case SoundDismissed():
            return _expire_once_heard(_dismiss(state))
        case SpeechStarted():
            return replace(state, utterances=state.utterances + 1, settling=None), ()
        case SpeechEnded(at=at, turn_probability=probability):
            return replace(state, voice_ended_at=at, turn_probability=probability), ()
        case _:
            assert_never(event)


def _moved(end: float, since: float, by: float) -> float:
    return end + by if end > since else end


def _synthesis_moved(synthesis: Synthesis | None, since: float, by: float) -> Synthesis | None:
    if synthesis is None or synthesis.ends_at is None:
        return synthesis
    return replace(synthesis, ends_at=_moved(synthesis.ends_at, since, by))


def _resume_playback(state: Conversation, at: float) -> Step:
    since = state.held_since
    if since is None:
        return state, ()
    by = at - since
    resumed = replace(
        state,
        playing=tuple(replace(each, ends_at=_moved(each.ends_at, since, by)) for each in state.playing),
        synthesizing=_synthesis_moved(state.synthesizing, since, by),
        interjected_until=_moved(state.interjected_until, since, by),
        uninterruptible=tuple(replace(each, until=_moved(each.until, since, by)) for each in state.uninterruptible),
        held_since=None,
    )
    if state.awaiting_hold is None:
        return resumed, ()
    return _await_hold(resumed, (), after=_heard_until(resumed, at) - at)


def _on_playback(state: Conversation, event: PlaybackPaused | PlaybackResumed) -> Step:
    if state.aside is not None:
        return state, ()
    match event:
        case PlaybackPaused(at=at):
            return replace(state, held_since=at if state.held_since is None else state.held_since), ()
        case PlaybackResumed(at=at):
            return _resume_playback(state, at)
        case _:
            assert_never(event)


def _on_order(state: Conversation, event: OrderFailed | OrderRan) -> Step:
    match event:
        case OrderFailed() if state.listening_paused:
            return state, (Dropped(),)
        case OrderFailed() if state.switching is not None:
            return _keep_failure(state, event)
        case OrderFailed():
            return _order_failed(state, event)
        case OrderRan(text=text, done=done, ran_at=ran_at):
            confirmed = () if state.listening_paused else (ConfirmOrder(done=done),)
            return replace(state, untold=(*state.untold, RanOrder(text=text, at=ran_at))), confirmed
        case _:
            assert_never(event)


def _on_lasted(state: Conversation, event: AnswerLasted | ConfirmationLasted) -> Step:
    match event:
        case AnswerLasted(ticket=ticket):
            return _unanswered(state, ticket)
        case ConfirmationLasted(ticket=ticket):
            return _expire(state, ticket)
        case _:
            assert_never(event)


def _on_wait(
    state: Conversation,
    event: SilenceLasted
    | HoldLasted
    | AnswerLasted
    | ConfirmationLasted
    | OrderFailed
    | OrderRan
    | AcknowledgementReady
    | AcknowledgementMissed,
) -> Step:
    match event:
        case SilenceLasted(ticket=ticket, at=at):
            return _forward(state, ticket, at)
        case HoldLasted(ticket=ticket):
            return _hold(state, ticket)
        case AnswerLasted() | ConfirmationLasted():
            return _on_lasted(state, event)
        case OrderFailed() | OrderRan():
            return _on_order(state, event)
        case AcknowledgementReady() | AcknowledgementMissed():
            return _on_acknowledgement(state, event)
        case _:
            assert_never(event)


def _on_activity(
    state: Conversation, event: AssistantBusy | AssistantIdle | TurnOver | ClipBackDue | ClipStopAsked
) -> Step:
    match event:
        case AssistantBusy(at=at):
            busy = replace(_work_unsaid(state), working=True, heard_from_claude_code=True)
            return (busy, ()) if busy.hearing else _await_hold_after_voice(busy, (), at)
        case AssistantIdle():
            idle = replace(
                state,
                working=False,
                heard_from_claude_code=True,
                discarding=False,
                confirming=state.confirming and state.at_work > 0,
            )
            return _say_no_work_is_left(*_quit_holding(_answering(idle, answering=False)))
        case TurnOver() | ClipBackDue() | ClipStopAsked():
            return _on_clip(state, event)
        case _:
            assert_never(event)


def _work_ends(state: Conversation, event: AgentsChanged) -> bool:
    return state.at_work > NONE_AT_WORK == event.at_work and not is_talking(state, event.at)


def _says_no_work_is_left(state: Conversation) -> bool:
    return state.announcing == Announce(at_work=NONE_AT_WORK)


def _work_unsaid(state: Conversation) -> Conversation:
    if not _says_no_work_is_left(state):
        return state
    return replace(state, announcing=None, work_ended=True)


def _work_answered(state: Conversation) -> Conversation:
    return replace(_work_unsaid(state), work_ended=False)


def _say_no_work_is_left(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if not state.work_ended:
        return state, commands
    left = replace(state, work_ended=False, announcing=Announce(at_work=NONE_AT_WORK))
    return _announce(left, commands)


def _hold_for_agents(state: Conversation, commands: tuple[Command, ...], at: float) -> Step:
    if not _is_quiet(state) or state.holding or state.awaiting_hold is not None:
        return state, commands
    return _await_hold_after_voice(state, commands, at)


def _on_agents(state: Conversation, event: AgentsChanged) -> Step:
    confirming = state.confirming and (event.at_work > 0 or state.working)
    changed = replace(state, at_work=event.at_work, work_ended=_work_ends(state, event), confirming=confirming)
    counted, commands = _hold_for_agents(*_quit_holding(changed), event.at)
    if event.at_work < ANNOUNCED_FROM:
        return replace(counted, announcing=None), commands
    return _announce(replace(counted, announcing=Announce(at_work=event.at_work)), commands)


def _ending(acknowledgement: Acknowledgement | None, until: float) -> Acknowledgement | None:
    if acknowledgement is None or acknowledgement.ends_at is not None:
        return acknowledgement
    return replace(acknowledgement, ends_at=until)


def _interject(state: Conversation, event: Interjected) -> Step:
    start = _heard_until(state, event.at)
    until = start + event.duration
    lasting = min(event.duration, event.uninterruptible_for)
    phrase = (Uninterruptible(lasting=lasting, until=start + lasting),) if lasting else ()
    left = tuple(each for each in state.uninterruptible if each.until > _played_until(state, event.at))
    interjected = replace(
        state,
        interjected_until=until,
        uninterruptible=(*left, *phrase),
        acknowledgement=_ending(state.acknowledgement, until),
    )
    if state.awaiting_hold is None:
        return interjected, ()
    return _await_hold(interjected, (), after=interjected.interjected_until - event.at)


def _reconfigure(state: Conversation, event: Reconfigured) -> Step:
    settings = event.settings
    return replace(
        state,
        end_of_turn=settings.end_of_turn,
        hold_music_delay=settings.hold_music_delay,
        unanswered_after=settings.unanswered_after,
        answered_most_words=settings.answered_most_words,
    ), ()


def _on_bridge(
    state: Conversation,
    event: AgentsChanged
    | Interjected
    | Reconfigured
    | Rebuilt
    | PlaybackPaused
    | PlaybackResumed
    | VoiceLoading
    | VoiceReady
    | VoiceFailed
    | AgentFailed
    | ConversationEnded
    | TransportSwitchAsked
    | TransportSwitched
    | TransportKept
    | TransportLost,
) -> Step:
    match event:
        case AgentsChanged():
            return _on_agents(state, event)
        case Interjected():
            return _interject(state, event)
        case Reconfigured():
            return _reconfigure(state, event)
        case Rebuilt() | TransportSwitchAsked() | TransportSwitched() | TransportKept() | TransportLost():
            return _on_reload(state, event)
        case PlaybackPaused() | PlaybackResumed():
            return _on_playback(state, event)
        case VoiceLoading() | VoiceReady() | VoiceFailed() | AgentFailed() | ConversationEnded():
            return _on_readiness(state, event)
        case _:
            assert_never(event)


def _ended(state: Conversation) -> Step:
    settings = TurnSettings(
        end_of_turn=state.end_of_turn,
        hold_music_delay=state.hold_music_delay,
        unanswered_after=state.unanswered_after,
        answered_most_words=state.answered_most_words,
    )
    ending = Ending(question=state.end_question, within=state.confirm_within)
    fresh = new_conversation(voice_ready=False, unanswered=state.unanswered, settings=settings, ending=ending)
    ended = replace(
        fresh,
        next_ticket=state.next_ticket,
        next_acknowledgement=state.next_acknowledgement,
        next_silence=state.next_silence,
        notifications=state.notifications,
        next_notification=state.next_notification,
        interjected_until=state.interjected_until,
        uninterruptible=state.uninterruptible,
        holding=state.holding,
        held_since=state.held_since,
        rebuilt=state.rebuilt,
        hung_up=True,
        switching=state.switching,
    )
    startup = (StopStartupMusic(),) if state.loading else ()
    listening = (ResumeListening(),) if state.listening_paused else ()
    return _stop_holding(ended, (*listening, *startup, *_cancelled(state), *_aside_dropped(state)))


def _cut_off(state: Conversation, at: float) -> Step:
    silenced = replace(
        state,
        aside=None,
        waiting=(),
        synthesizing=None,
        playing=(),
        paused=None,
        interrupted=False,
        awaiting_hold=None,
        awaiting_acknowledgement=None,
        interjected_until=at,
        uninterruptible=(),
        ending=False,
        confirmation=None,
    )
    told = Tell(news=BridgeCut(talking=is_talking(state, at) or state.aside is not None))
    cut = (CutOff(at=at), StopRequestedMusic(), RefuseTools(), told)
    return _stop_holding(silenced, (*_cancelled(state), *_aside_dropped(state), *cut))


def _ask(state: Conversation, event: NotificationAsked) -> Step:
    ticket = state.next_notification
    asked = Notification(
        ticket=ticket, sentence=event.sentence, kind=event.kind, uninterruptible_for=event.uninterruptible_for
    )
    return replace(state, notifications=(*state.notifications, asked), next_notification=ticket + 1), (
        VoiceNotification(ticket=ticket, sentence=event.sentence),
        AwaitExpiry(ticket=ticket, after=event.expires_after),
    )


def _with_voice(
    each: Notification | VoicedNotification, event: NotificationVoiced
) -> Notification | VoicedNotification:
    if each.ticket != event.ticket:
        return each
    return VoicedNotification(
        ticket=each.ticket,
        sentence=each.sentence,
        kind=each.kind,
        uninterruptible_for=each.uninterruptible_for,
        pcm=event.pcm,
    )


def _ready(state: Conversation, event: NotificationVoiced) -> Step:
    voiced = tuple(_with_voice(each, event) for each in state.notifications)
    return _notify(replace(state, notifications=voiced), commands=())


def _miss(state: Conversation, ticket: int) -> Step:
    missed = tuple(each for each in state.notifications if each.ticket == ticket)
    if not missed:
        return state, ()
    left = tuple(each for each in state.notifications if each.ticket != ticket)
    return replace(state, notifications=left), (Tell(news=NotificationMissed(kind=missed[0].kind)),)


def _on_end_asked(state: Conversation, event: CutAsked | LeaveAsked) -> Step:
    match event:
        case CutAsked(at=at):
            return _cut_off(state, at)
        case LeaveAsked(at=at):
            return _leave(state, at)
        case _:
            assert_never(event)


def _on_program(
    state: Conversation,
    event: CutAsked
    | LeaveAsked
    | PauseAsked
    | ResumeAsked
    | NotificationAsked
    | NotificationVoiced
    | NotificationUnvoiced
    | NotificationExpired,
) -> Step:
    match event:
        case CutAsked() | LeaveAsked():
            return _on_end_asked(state, event)
        case PauseAsked() | ResumeAsked():
            return _on_listening(state, event)
        case NotificationAsked():
            return _ask(state, event)
        case NotificationVoiced():
            return _ready(state, event)
        case NotificationExpired() if state.listening_paused or state.switching is not None:
            return state, ()
        case NotificationUnvoiced(ticket=ticket) | NotificationExpired(ticket=ticket):
            return _miss(state, ticket)
        case _:
            assert_never(event)


def _unready_speaker(
    state: Conversation, event: VoiceDetected | Transcribed | SoundDismissed | SpeechStarted | SpeechEnded
) -> Step:
    match event:
        case Transcribed(noise=False, ordered=Ordering.RESUME, text=text) if state.hung_up:
            return replace(state, hung_up=False), (RunOrder(text=text),)
        case Transcribed(noise=False):
            return state, (Dropped(),)
        case _:
            return state, ()


def _unheeded_speaker(
    state: Conversation, event: VoiceDetected | Transcribed | SoundDismissed | SpeechStarted | SpeechEnded
) -> Step:
    match event:
        case VoiceDetected():
            return state, ()
        case Transcribed(noise=False, ordered=Ordering.NAMED, text=text):
            return _transcribed(state), (RunOrder(text=text),)
        case Transcribed(noise=False):
            return _transcribed(state), (Dropped(),)
        case Transcribed() | SoundDismissed():
            return _transcribed(state), ()
        case SpeechStarted() | SpeechEnded():
            return _on_speaker(state, event)
        case _:
            assert_never(event)


def _loading(state: Conversation, *, said: bool) -> Step:
    if state.voice_ready or state.loading:
        return state, ()
    notice = () if said else (SayVoiceStarting(),)
    return replace(state, loading=True), (*notice, StartStartupMusic())


def _voice_ready(state: Conversation, event: VoiceReady) -> Step:
    if state.voice_ready:
        return state, ()
    ready = replace(state, voice_ready=True, loading=False)
    if not state.loading:
        return ready, ()
    return _synthesize_next(replace(ready, waiting=(*event.sentences, *ready.waiting)), (StopStartupMusic(),))


def _voice_failed(state: Conversation) -> Step:
    if state.voice_ready:
        return state, ()
    silenced = (StopStartupMusic(),) if state.loading else ()
    return replace(state, loading=False), (*silenced, SayVoiceFailed())


def _on_readiness(
    state: Conversation, event: VoiceLoading | VoiceReady | VoiceFailed | AgentFailed | ConversationEnded
) -> Step:
    match event:
        case VoiceLoading(said=said):
            return _loading(state, said=said)
        case VoiceReady():
            return _voice_ready(state, event)
        case VoiceFailed():
            return _voice_failed(state)
        case AgentFailed():
            return state, (SayAgentFailed(),)
        case ConversationEnded():
            return _ended(state)
        case _:
            assert_never(event)


def _from_speaker(
    state: Conversation, event: VoiceDetected | Transcribed | SoundDismissed | SpeechStarted | SpeechEnded
) -> Step:
    if not state.voice_ready:
        return _unready_speaker(state, event)
    if state.listening_paused:
        return _unheeded_speaker(state, event)
    return _on_speaker(state, event)


def _forward_heard(state: Conversation) -> Step:
    if not state.heard:
        return state, ()
    text = " ".join(state.heard)
    settled = replace(state, heard=(), settling=None, ordering=False)
    if state.ordering:
        return settled, (RunOrder(text=text),)
    forward = Forward(text=text, interrupted=state.interrupted, pieces=len(state.heard), failure=None, ran=state.untold)
    told = replace(settled, working=True, reply_heard=False, replied=False, untold=())
    return _await_answer(told, (forward,))


def _pause(state: Conversation, event: PauseAsked) -> Step:
    taken = _transcribed(state) if event.spoken else state
    if taken.listening_paused or not taken.voice_ready:
        return taken, ()
    told, forwarded = _forward_heard(taken)
    stopped = () if told.paused is None else told.paused.sentences
    paused = replace(
        told,
        listening_paused=True,
        hearing=False,
        interrupted=False,
        paused=None,
        waiting=(*stopped, *told.waiting),
        awaiting_hold=None,
        awaiting_acknowledgement=None,
    )
    return _stop_holding(paused, (*forwarded, PauseListening()))


def _resume_listening(state: Conversation, event: ResumeAsked) -> Step:
    if not state.listening_paused:
        return _noise(state) if event.spoken else (state, ())
    taken = _transcribed(state) if event.spoken else state
    resumed, commands = _synthesize_next(replace(taken, listening_paused=False), (ResumeListening(),))
    return _await_hold_after_voice(resumed, commands, event.at)


def _on_listening(state: Conversation, event: PauseAsked | ResumeAsked) -> Step:
    match event:
        case PauseAsked():
            return _pause(state, event)
        case ResumeAsked():
            return _resume_listening(state, event)
        case _:
            assert_never(event)


def _step(state: Conversation, event: Event) -> Step:
    match event:
        case Asked() | Voiced() | Synthesized() | SynthesisFailed():
            return _on_claude(state, event)
        case VoiceDetected() | Transcribed() | SoundDismissed() | SpeechStarted() | SpeechEnded():
            return _from_speaker(state, event)
        case (
            SilenceLasted()
            | HoldLasted()
            | AnswerLasted()
            | ConfirmationLasted()
            | OrderFailed()
            | OrderRan()
            | AcknowledgementReady()
            | AcknowledgementMissed()
        ):
            return _on_wait(state, event)
        case AssistantBusy() | AssistantIdle() | TurnOver() | ClipBackDue() | ClipStopAsked():
            return _on_activity(state, event)
        case (
            AgentsChanged()
            | Interjected()
            | Reconfigured()
            | Rebuilt()
            | PlaybackPaused()
            | PlaybackResumed()
            | VoiceLoading()
            | VoiceReady()
            | VoiceFailed()
            | AgentFailed()
            | ConversationEnded()
            | TransportSwitchAsked()
            | TransportSwitched()
            | TransportKept()
            | TransportLost()
        ):
            return _on_bridge(state, event)
        case (
            CutAsked()
            | PauseAsked()
            | ResumeAsked()
            | LeaveAsked()
            | NotificationAsked()
            | NotificationVoiced()
            | NotificationUnvoiced()
            | NotificationExpired()
        ):
            return _on_program(state, event)
        case _:
            assert_never(event)


def _switch(state: Conversation) -> Step:
    if state.switching is not None:
        return state, ()
    asked = replace(state, switching=Switching.ASKED, awaiting_acknowledgement=None)
    synthesis = state.synthesizing
    if synthesis is None or synthesis.ends_at is not None:
        return asked, ()
    put_back = replace(asked, synthesizing=None, waiting=(synthesis.sentence, *state.waiting))
    return put_back, _cancelled(state)


def _end_switch(state: Conversation, said: Command) -> Step:
    if state.switching is None:
        return state, ()
    released, failures = _forward_failures(replace(state, switching=None))
    told, forwarded = (released, ()) if released.hearing else _forward_heard(released)
    return _synthesize_next(told, (said, *failures, *forwarded))


def _lose_transport(state: Conversation) -> Step:
    if state.switching is None:
        return state, ()
    return replace(state, switching=Switching.RECOVERING), ()


def _on_reload(
    state: Conversation, event: Rebuilt | TransportSwitchAsked | TransportSwitched | TransportKept | TransportLost
) -> Step:
    match event:
        case Rebuilt():
            return replace(state, rebuilt=True), ()
        case TransportSwitchAsked():
            return _switch(state)
        case TransportSwitched():
            return _end_switch(state, SayTransportChanged())
        case TransportKept():
            return _end_switch(state, SayTransportFailed())
        case TransportLost():
            return _lose_transport(state)
        case _:
            assert_never(event)


def _hand_over(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if state.switching is not Switching.ASKED or state.synthesizing is not None:
        return state, commands
    until = max((state.interjected_until, *(scheduled.ends_at for scheduled in state.playing)))
    return replace(state, switching=Switching.HANDED_OVER), (*commands, HandOverTransport(until=until))


def _ready_to_come_back(state: Conversation, aside: Aside) -> bool:
    return not (aside.answering or state.listening_paused or state.hearing or state.utterances or unspoken(state))


def _await_clip_back(state: Conversation, commands: tuple[Command, ...]) -> Step:
    aside = state.aside
    if aside is None or aside.coming_back is not None or not _ready_to_come_back(state, aside):
        return state, commands
    ticket = state.next_silence
    until = max((aside.since, state.interjected_until, *(each.ends_at for each in state.playing)))
    return replace(state, next_silence=ticket + 1, aside=replace(aside, coming_back=ticket)), (
        *commands,
        AwaitClipBack(ticket=ticket, until=until),
    )


def _brought_back(state: Conversation, aside: Aside, at: float) -> Step:
    by = at - aside.since
    streaming = aside.streaming
    back = replace(
        state,
        aside=None,
        playing=(
            *(each for each in state.playing if each.plays_at(at)),
            *(replace(each, ends_at=each.ends_at + by) for each in aside.playing),
        ),
        synthesizing=None
        if streaming is None
        else Synthesis(ticket=streaming.ticket, sentence=streaming.sentence, ends_at=streaming.ends_at + by),
        waiting=(*aside.waiting, *state.waiting),
        held_since=at,
    )
    return _synthesize_next(back, (SetClipAside(aside=False),))


def _come_back(state: Conversation, event: ClipBackDue) -> Step:
    aside = state.aside
    if aside is None or aside.coming_back != event.ticket:
        return state, ()
    waiting = replace(aside, coming_back=None)
    if not _ready_to_come_back(state, waiting) or _heard_until(state, event.at) > event.at:
        return replace(state, aside=waiting), ()
    return _brought_back(state, waiting, event.at)


def _without_clip(entries: tuple[Scheduled, ...], clip: Scheduled | None, at: float) -> tuple[Scheduled, ...]:
    if clip is None:
        return entries
    left = clip.ends_at - at
    index = entries.index(clip)
    return (*entries[:index], *(replace(each, ends_at=each.ends_at - left) for each in entries[index + 1 :]))


def _clip_of(entries: tuple[Scheduled, ...], at: float) -> Scheduled | None:
    return next((each for each in entries if isinstance(each.sentence, Recording) and each.plays_at(at)), None)


def _streams_clip(streaming: Streaming | None) -> bool:
    return streaming is not None and isinstance(streaming.sentence, Recording)


def _stop_aside_clip(state: Conversation, aside: Aside) -> Step:
    streaming = aside.streaming
    clip_streaming = _streams_clip(streaming)
    stopped = replace(
        aside,
        playing=_without_clip(aside.playing, _clip_of(aside.playing, aside.since), aside.since),
        streaming=None if clip_streaming else streaming,
    )
    cancel = (CancelSynthesis(ticket=streaming.ticket),) if streaming is not None and clip_streaming else ()
    return replace(state, aside=stopped), (*cancel, StopClip())


def _stop_clip(state: Conversation, at: float) -> Step:
    if state.aside is not None:
        return _stop_aside_clip(state, state.aside)
    if _streams_clip(_streaming(state.synthesizing)):
        return _synthesize_next(replace(state, synthesizing=None), (*_cancelled(state), StopClip()))
    until = _played_until(state, at)
    clip = _clip_of(state.playing, until)
    if clip is None:
        return state, ()
    stopped = replace(
        state,
        playing=_without_clip(state.playing, clip, until),
        synthesizing=_synthesis_moved(state.synthesizing, clip.ends_at, until - clip.ends_at),
    )
    return _synthesize_next(stopped, (StopClip(),))


def _on_clip(state: Conversation, event: TurnOver | ClipBackDue | ClipStopAsked) -> Step:
    match event:
        case TurnOver():
            return _answering(state, answering=False), ()
        case ClipBackDue():
            return _come_back(state, event)
        case ClipStopAsked(at=at):
            return _stop_clip(state, at)
        case _:
            assert_never(event)


def _take_rebuilt(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if not state.rebuilt or state.holding or not _is_quiet(state):
        return state, commands
    return replace(state, rebuilt=False), (*commands, TakeRebuilt())


def step(state: Conversation, event: Event) -> Step:
    return _hand_over(*_take_rebuilt(*_await_clip_back(*_step(state, event))))
