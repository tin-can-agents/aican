from collections import Counter
from dataclasses import fields, replace
from functools import reduce

from hypothesis import given
from hypothesis import strategies as st

from aican.features.conversation.domain.end_of_turn import Combination, EndOfTurn, EndRule
from aican.features.conversation.domain.turn_taking import (
    ANNOUNCED_FROM,
    Acknowledge,
    AcknowledgementMissed,
    AcknowledgementReady,
    AgentsChanged,
    Announce,
    AnswerLasted,
    Aside,
    Asked,
    AssistantBusy,
    AssistantIdle,
    AwaitAnswer,
    AwaitConfirmation,
    AwaitHold,
    AwaitSilence,
    CancelSynthesis,
    ClipBackDue,
    ClipStopAsked,
    Command,
    Confirmation,
    ConfirmationLasted,
    Conversation,
    ConversationEnded,
    CutAsked,
    Ending,
    Event,
    Forward,
    HoldLasted,
    Interjected,
    KeepSession,
    Leave,
    LeaveAsked,
    NotificationAsked,
    NotificationExpired,
    NotificationMissed,
    NotificationSaid,
    NotificationUnvoiced,
    NotificationVoiced,
    OrderDone,
    OrderFailed,
    Ordering,
    OrderRan,
    PauseAsked,
    PauseListening,
    Play,
    PlayAcknowledgement,
    PlaybackPaused,
    PlaybackResumed,
    RanOrder,
    Rebuilt,
    Reconfigured,
    Recording,
    RefuseTools,
    ResumeAsked,
    ResumeListening,
    RunOrder,
    SayNotification,
    SilenceLasted,
    SoundDismissed,
    SpeechEnded,
    SpeechStarted,
    StartHoldMusic,
    StopHoldMusic,
    SynthesisFailed,
    Synthesize,
    Synthesized,
    TakeRebuilt,
    Tell,
    Transcribed,
    TransportKept,
    TransportLost,
    TransportSwitchAsked,
    TransportSwitched,
    TurnOver,
    TurnSettings,
    Voiced,
    VoiceDetected,
    VoiceFailed,
    VoiceLoading,
    VoiceReady,
    new_conversation,
    step,
    unspoken,
)

TICKETS = st.integers(min_value=0, max_value=2)
AT_ONCE = EndOfTurn(rules=(), combine=Combination.FIRST_WINS, settle=0.0)
PROBABILITIES = st.floats(min_value=0.0, max_value=1.0)
MOMENTS = st.floats(min_value=0.0, max_value=100.0)
RULES = st.builds(EndRule, silence=MOMENTS, turn_probability=st.none() | PROBABILITIES, complete_text=st.booleans())
ENDS_OF_TURN = st.builds(
    EndOfTurn,
    rules=st.lists(RULES, max_size=3).map(tuple),
    combine=st.sampled_from(Combination),
    settle=MOMENTS,
)
SAID = st.text(min_size=1) | st.builds(Recording, name=st.just("song"), path=st.just("/music/song.ogg"))
TURN_SETTINGS = st.builds(
    TurnSettings,
    end_of_turn=ENDS_OF_TURN,
    hold_music_delay=MOMENTS,
    unanswered_after=MOMENTS,
    answered_most_words=st.integers(min_value=1, max_value=12),
)
EVENTS: st.SearchStrategy[Event] = st.one_of(
    st.builds(Asked, sentences=st.lists(SAID, max_size=3).map(tuple), ending=st.booleans()),
    st.builds(AssistantBusy, at=MOMENTS),
    st.builds(AssistantIdle),
    st.builds(Voiced, ticket=TICKETS, pcm=st.just(b""), duration=st.floats(min_value=0.0, max_value=5.0), at=MOMENTS),
    st.builds(Synthesized, ticket=TICKETS, at=MOMENTS),
    st.builds(SynthesisFailed, ticket=TICKETS),
    st.builds(VoiceDetected, at=MOMENTS),
    st.builds(
        Transcribed,
        text=st.text(),
        at=MOMENTS,
        noise=st.booleans(),
        stops=st.booleans(),
        answered=st.booleans(),
        approving=st.booleans(),
        confirming=st.booleans(),
        ordered=st.none() | st.sampled_from(Ordering),
    ),
    st.builds(PauseAsked, spoken=st.booleans()),
    st.builds(ResumeAsked, spoken=st.booleans(), at=MOMENTS),
    st.builds(SoundDismissed),
    st.builds(SpeechStarted, at=MOMENTS),
    st.builds(SpeechEnded, at=MOMENTS, turn_probability=st.none() | PROBABILITIES),
    st.builds(PlaybackPaused, at=MOMENTS),
    st.builds(PlaybackResumed, at=MOMENTS),
    st.builds(SilenceLasted, ticket=TICKETS, at=MOMENTS),
    st.builds(HoldLasted, ticket=TICKETS),
    st.builds(AnswerLasted, ticket=TICKETS),
    st.builds(ConfirmationLasted, ticket=TICKETS),
    st.builds(AgentsChanged, at_work=st.integers(min_value=0, max_value=8), at=MOMENTS),
    st.builds(
        Interjected,
        duration=st.floats(min_value=0.0, max_value=5.0),
        uninterruptible_for=st.floats(min_value=0.0, max_value=5.0),
        at=MOMENTS,
    ),
    st.builds(CutAsked, at=MOMENTS),
    st.builds(
        NotificationAsked,
        sentence=st.text(min_size=1),
        kind=st.sampled_from(("timer", "task")),
        expires_after=st.floats(min_value=0.0, max_value=600.0),
        uninterruptible_for=st.floats(min_value=0.0, max_value=5.0),
    ),
    st.builds(NotificationVoiced, ticket=TICKETS, pcm=st.just(b"notice")),
    st.builds(NotificationUnvoiced, ticket=TICKETS),
    st.builds(NotificationExpired, ticket=TICKETS),
    st.builds(Reconfigured, settings=TURN_SETTINGS),
    st.builds(Rebuilt),
    st.builds(OrderFailed, text=st.text(), reason=st.text(min_size=1), at=MOMENTS),
    st.builds(
        OrderRan,
        text=st.text(),
        done=st.just(OrderDone(order=None, channel=None, at_limit=False)),
        at=MOMENTS,
        ran_at=st.datetimes(),
    ),
    st.builds(VoiceLoading, said=st.booleans()),
    st.builds(LeaveAsked, at=st.floats(min_value=0.0, max_value=100.0)),
    st.builds(VoiceFailed),
    st.builds(VoiceReady, sentences=st.lists(st.text(min_size=1), max_size=2).map(tuple)),
    st.builds(ConversationEnded),
    st.builds(TurnOver),
    st.builds(ClipBackDue, ticket=TICKETS, at=MOMENTS),
    st.builds(ClipStopAsked, at=MOMENTS),
    st.builds(AcknowledgementReady, ticket=TICKETS, words=st.text(), sentence=st.text(min_size=1), pcm=st.just(b"")),
    st.builds(AcknowledgementMissed, ticket=TICKETS),
    st.builds(TransportSwitchAsked),
    st.builds(TransportSwitched),
    st.builds(TransportKept),
    st.builds(TransportLost),
)
RECONFIGURATIONS = st.builds(Reconfigured, settings=TURN_SETTINGS)
START = new_conversation(
    voice_ready=True,
    unanswered=("Claude Code does not answer.",),
    settings=TurnSettings(end_of_turn=AT_ONCE, hold_music_delay=0.0, unanswered_after=0.0, answered_most_words=5),
    ending=Ending(question=("Shall I end the session?",), within=10.0),
)
LOADING = replace(START, voice_ready=False)
FLAGS = [field.name for field in fields(Conversation) if field.type is bool]
ASIDE_FLAGS = [field.name for field in fields(Aside) if field.type is bool]


def commands_from(start: Conversation, events: list[Event]) -> tuple[Command, ...]:
    def advance(
        history: tuple[Conversation, tuple[Command, ...]], event: Event
    ) -> tuple[Conversation, tuple[Command, ...]]:
        state, commands = step(history[0], event)
        return state, (*history[1], *commands)

    return reduce(advance, events, (start, ()))[1]


def commands_of(events: list[Event]) -> tuple[Command, ...]:
    return commands_from(START, events)


def reused_tickets(commands: tuple[Command, ...]) -> list[int]:
    tickets = Counter(command.ticket for command in commands if isinstance(command, Synthesize))
    return [ticket for ticket, count in tickets.items() if count > 1]


def forwards(commands: tuple[Command, ...]) -> int:
    return sum(1 for command in commands if isinstance(command, Forward | RunOrder))


def words(events: list[Event]) -> int:
    return sum(
        1 for event in events if (isinstance(event, Transcribed) and not event.noise) or isinstance(event, OrderFailed)
    )


@given(st.lists(EVENTS, max_size=50))
def test_words_are_never_forwarded_more_often_than_they_are_said(events: list[Event]) -> None:
    assert forwards(commands_of(events)) <= words(events)


@given(st.lists(EVENTS, max_size=50))
def test_a_synthesis_ticket_is_never_reused(events: list[Event]) -> None:
    assert reused_tickets(commands_of(events)) == []


def states_from(start: Conversation, events: list[Event]) -> list[Conversation]:
    def advance(states: list[Conversation], event: Event) -> list[Conversation]:
        return [*states, step(states[-1], event)[0]]

    return reduce(advance, events, [start])


def states_of(events: list[Event]) -> list[Conversation]:
    return states_from(START, events)


def not_booleans(states: list[Conversation]) -> list[tuple[str, object]]:
    conversation: list[tuple[str, object]] = [(name, getattr(state, name)) for state in states for name in FLAGS]
    aside: list[tuple[str, object]] = [
        (name, getattr(state.aside, name)) for state in states if state.aside for name in ASIDE_FLAGS
    ]
    return [(name, value) for name, value in (*conversation, *aside) if not isinstance(value, bool)]


def wait_tickets(commands: tuple[Command, ...]) -> list[int]:
    return [
        command.ticket
        for command in commands
        if isinstance(command, AwaitSilence | AwaitHold | AwaitAnswer | AwaitConfirmation)
    ]


def test_the_flags_of_the_conversation_are_its_boolean_fields() -> None:
    assert len(FLAGS) == 21


def resumes_run(start: Conversation, events: list[Event]) -> int:
    def advance(history: tuple[Conversation, int], event: Event) -> tuple[Conversation, int]:
        state, commands = step(history[0], event)
        resumed = isinstance(event, Transcribed) and event.ordered is Ordering.RESUME
        return state, history[1] + sum(1 for command in commands if resumed and isinstance(command, RunOrder))

    return reduce(advance, events, (start, 0))[1]


def goodbyes(events: list[Event]) -> int:
    return sum(1 for event in events if isinstance(event, ConversationEnded))


@given(st.lists(EVENTS, max_size=50))
def test_an_order_to_resume_runs_at_most_once_per_goodbye(events: list[Event]) -> None:
    assert resumes_run(LOADING, events) <= goodbyes(events)


def test_a_clip_set_aside_has_one_flag() -> None:
    assert ASIDE_FLAGS == ["answering"]


@given(st.lists(EVENTS, max_size=50))
def test_every_flag_of_the_conversation_stays_a_boolean(events: list[Event]) -> None:
    assert not_booleans(states_of(events)) == []


@given(st.lists(EVENTS, max_size=50))
def test_every_flag_stays_a_boolean_from_a_voice_still_loading(events: list[Event]) -> None:
    assert not_booleans(states_from(LOADING, events)) == []


@given(st.lists(EVENTS, max_size=50))
def test_a_wait_ticket_is_never_reused(events: list[Event]) -> None:
    tickets = wait_tickets(commands_of(events))
    assert len(tickets) == len(set(tickets))


def announced(commands: tuple[Command, ...]) -> int:
    return sum(1 for command in commands if isinstance(command, Announce))


def changes(events: list[Event]) -> int:
    return sum(1 for event in events if isinstance(event, AgentsChanged))


@given(st.lists(EVENTS, max_size=50))
def test_agents_are_never_announced_more_often_than_they_change(events: list[Event]) -> None:
    assert announced(commands_of(events)) <= changes(events)


def announced_counts(commands: tuple[Command, ...]) -> list[int]:
    return [command.at_work for command in commands if isinstance(command, Announce)]


@given(st.lists(EVENTS, max_size=50))
def test_fewer_than_two_agents_at_work_are_never_announced(events: list[Event]) -> None:
    assert all(count >= ANNOUNCED_FROM for count in announced_counts(commands_of(events)))


def announced_while_heard(events: list[Event]) -> list[Announce]:
    def advance(history: tuple[Conversation, list[Announce]], event: Event) -> tuple[Conversation, list[Announce]]:
        state, commands = step(history[0], event)
        heard = state.hearing or state.utterances > 0
        return state, [*history[1], *(command for command in commands if heard and isinstance(command, Announce))]

    return reduce(advance, events, (START, list[Announce]()))[1]


@given(st.lists(EVENTS, max_size=50))
def test_no_announcement_is_made_while_the_speaker_is_heard(events: list[Event]) -> None:
    assert announced_while_heard(events) == []


def replayed(event: Event, cancelled: frozenset[int], commands: tuple[Command, ...]) -> list[int]:
    if isinstance(event, Voiced) and event.ticket in cancelled and Play(pcm=event.pcm, clip=False) in commands:
        return [event.ticket]
    return []


def played_after_their_cancel(events: list[Event]) -> list[int]:
    def advance(
        history: tuple[Conversation, frozenset[int], list[int]], event: Event
    ) -> tuple[Conversation, frozenset[int], list[int]]:
        state, cancelled, played = history
        later, commands = step(state, event)
        abandoned = {command.ticket for command in commands if isinstance(command, CancelSynthesis)}
        return later, cancelled | abandoned, [*played, *replayed(event, cancelled, commands)]

    return reduce(advance, events, (START, frozenset[int](), list[int]()))[2]


@given(st.lists(EVENTS, max_size=50))
def test_a_cancelled_synthesis_is_never_played(events: list[Event]) -> None:
    assert played_after_their_cancel(events) == []


def ended_by(event: Event, ticket: int) -> bool:
    return isinstance(event, Synthesized | SynthesisFailed) and event.ticket == ticket


def arriving(state: Conversation) -> set[int]:
    aside = None if state.aside is None else state.aside.streaming
    return {synthesis.ticket for synthesis in (state.synthesizing, aside) if synthesis is not None}


def orphaned(state: Conversation, event: Event) -> list[int]:
    before = state.synthesizing
    later, commands = step(state, event)
    if before is None or ended_by(event, before.ticket) or CancelSynthesis(ticket=before.ticket) in commands:
        return []
    return [] if before.ticket in arriving(later) else [before.ticket]


def dropped_without_cancel(events: list[Event]) -> list[int]:
    def advance(history: tuple[Conversation, list[int]], event: Event) -> tuple[Conversation, list[int]]:
        state, orphans = history
        return step(state, event)[0], [*orphans, *orphaned(state, event)]

    return reduce(advance, events, (START, list[int]()))[1]


@given(st.lists(EVENTS, max_size=50))
def test_a_synthesis_dropped_before_its_voice_ended_is_cancelled(events: list[Event]) -> None:
    assert dropped_without_cancel(events) == []


def music_changes(commands: tuple[Command, ...]) -> str:
    return "".join(
        "+" if isinstance(command, StartHoldMusic) else "-"
        for command in commands
        if isinstance(command, StartHoldMusic | StopHoldMusic)
    )


@given(st.lists(EVENTS, max_size=50))
def test_the_hold_music_never_starts_twice_without_a_stop_between(events: list[Event]) -> None:
    assert "++" not in music_changes(commands_of(events))


def hold_music_starts_over_the_speaker(states: list[Conversation], events: list[Event]) -> list[Conversation]:
    return [
        before
        for before, event in zip(states, events, strict=False)
        if StartHoldMusic() in step(before, event)[1] and (before.hearing or before.utterances)
    ]


@given(st.lists(EVENTS, max_size=50))
def test_the_hold_music_never_starts_while_the_speaker_is_heard(events: list[Event]) -> None:
    assert hold_music_starts_over_the_speaker(states_of(events), events) == []


def state_after(events: list[Event]) -> Conversation:
    return reduce(lambda state, event: step(state, event)[0], events, START)


@given(st.lists(EVENTS, max_size=50), MOMENTS)
def test_a_cut_leaves_nothing_to_say_nor_to_resume(events: list[Event], at: float) -> None:
    cut, _ = step(state_after(events), CutAsked(at=at))
    assert (unspoken(cut), cut.playing, cut.paused, cut.holding) == ((), (), None, False)


@given(st.lists(EVENTS, max_size=50), MOMENTS)
def test_a_cut_always_refuses_the_tools_and_tells_the_assistant(events: list[Event], at: float) -> None:
    _, commands = step(state_after(events), CutAsked(at=at))
    told = [command for command in commands if isinstance(command, Tell)]
    assert (RefuseTools() in commands, len(told)) == (True, 1)


def notified_while_heard(events: list[Event]) -> list[SayNotification]:
    def advance(
        history: tuple[Conversation, list[SayNotification]], event: Event
    ) -> tuple[Conversation, list[SayNotification]]:
        state, commands = step(history[0], event)
        heard = state.hearing or state.utterances > 0
        said = (command for command in commands if heard and isinstance(command, SayNotification))
        return state, [*history[1], *said]

    return reduce(advance, events, (START, list[SayNotification]()))[1]


@given(st.lists(EVENTS, max_size=50))
def test_no_notification_is_said_while_the_speaker_is_heard(events: list[Event]) -> None:
    assert notified_while_heard(events) == []


def asked(events: list[Event]) -> int:
    return sum(1 for event in events if isinstance(event, NotificationAsked))


def told_about_notifications(commands: tuple[Command, ...]) -> int:
    news = (command.news for command in commands if isinstance(command, Tell))
    return sum(1 for each in news if isinstance(each, NotificationSaid | NotificationMissed))


@given(st.lists(EVENTS, max_size=50))
def test_the_assistant_is_told_of_each_notification_at_most_once(events: list[Event]) -> None:
    assert told_about_notifications(commands_of(events)) <= asked(events)


def said_and_told(commands: tuple[Command, ...]) -> tuple[int, int]:
    said = sum(1 for command in commands if isinstance(command, SayNotification))
    news = (command.news for command in commands if isinstance(command, Tell))
    return said, sum(1 for each in news if isinstance(each, NotificationSaid))


@given(st.lists(EVENTS, max_size=50))
def test_every_notification_said_is_told_to_the_assistant(events: list[Event]) -> None:
    said, told = said_and_told(commands_of(events))
    assert said == told


def reconfigured_from(events: list[Event], reconfiguration: Reconfigured) -> Conversation:
    return step(states_of(events)[-1], reconfiguration)[0]


def with_settings_of(state: Conversation, reconfiguration: Reconfigured) -> Conversation:
    return replace(
        state,
        end_of_turn=reconfiguration.settings.end_of_turn,
        hold_music_delay=reconfiguration.settings.hold_music_delay,
        unanswered_after=reconfiguration.settings.unanswered_after,
        answered_most_words=reconfiguration.settings.answered_most_words,
    )


@given(st.lists(EVENTS, max_size=50), RECONFIGURATIONS)
def test_a_reconfiguration_commands_nothing(events: list[Event], reconfiguration: Reconfigured) -> None:
    assert step(states_of(events)[-1], reconfiguration)[1] == ()


@given(st.lists(EVENTS, max_size=50), RECONFIGURATIONS)
def test_a_reconfiguration_changes_only_the_settings_it_carries(
    events: list[Event], reconfiguration: Reconfigured
) -> None:
    assert reconfigured_from(events, reconfiguration) == with_settings_of(states_of(events)[-1], reconfiguration)


def takes_while_busy(events: list[Event]) -> list[Conversation]:
    def busy_takes(state: Conversation, event: Event) -> bool:
        after, commands = step(state, event)
        busy = after.hearing or after.utterances > 0 or after.ending or after.holding or bool(unspoken(after))
        return busy and TakeRebuilt() in commands

    states = states_of(events)
    return [state for state, event in zip(states, events, strict=False) if busy_takes(state, event)]


@given(st.lists(EVENTS, max_size=50))
def test_a_rebuilt_voice_is_never_taken_while_something_is_said_heard_or_held(events: list[Event]) -> None:
    assert takes_while_busy(events) == []


def takes(events: list[Event]) -> int:
    return sum(1 for command in commands_of(events) if isinstance(command, TakeRebuilt))


def rebuilds(events: list[Event]) -> int:
    return sum(1 for event in events if isinstance(event, Rebuilt))


@given(st.lists(EVENTS, max_size=50))
def test_a_rebuilt_voice_is_never_taken_more_often_than_it_is_rebuilt(events: list[Event]) -> None:
    assert takes(events) <= rebuilds(events)


def left_waiting_while_quiet(events: list[Event]) -> list[Conversation]:
    return [
        state
        for state in states_of(events)
        if state.rebuilt
        and not (state.hearing or state.utterances > 0 or state.ending or state.holding or unspoken(state))
    ]


@given(st.lists(EVENTS, max_size=50))
def test_a_rebuilt_voice_never_waits_while_the_conversation_is_quiet(events: list[Event]) -> None:
    assert left_waiting_while_quiet(events) == []


UNREADY = replace(START, voice_ready=False)


def heard_and_taken(commands: tuple[Command, ...]) -> list[Command]:
    return [
        command
        for command in commands
        if isinstance(command, RunOrder) or (isinstance(command, Forward) and command.failure is None)
    ]


@given(st.lists(EVENTS.filter(lambda event: not isinstance(event, VoiceReady)), max_size=50))
def test_nothing_heard_is_taken_before_the_voice_is_ready(events: list[Event]) -> None:
    assert heard_and_taken(commands_from(UNREADY, events)) == []


@given(st.lists(EVENTS, max_size=50))
def test_words_heard_and_not_yet_forwarded_are_still_being_heard_or_held_by_a_switch(events: list[Event]) -> None:
    held = [state for state in states_of(events) if state.heard and not state.hearing]
    assert [state for state in held if state.switching is None] == []


@given(st.lists(EVENTS, max_size=50))
def test_a_silence_is_awaited_only_after_words_heard(events: list[Event]) -> None:
    assert [state for state in states_of(events) if state.settling is not None and not state.heard] == []


def commands_while_paused(events: list[Event]) -> list[Command]:
    def advance(history: tuple[Conversation, list[Command]], event: Event) -> tuple[Conversation, list[Command]]:
        state, commands = step(history[0], event)
        paused = history[0].listening_paused and state.listening_paused
        return state, [*history[1], *(commands if paused else ())]

    return reduce(advance, events, (START, list[Command]()))[1]


@given(st.lists(EVENTS, max_size=50))
def test_nothing_is_forwarded_acknowledged_said_or_held_while_the_listening_is_paused(events: list[Event]) -> None:
    unheard = Forward | Acknowledge | PlayAcknowledgement | Synthesize | SayNotification | Announce | StartHoldMusic
    assert [command for command in commands_while_paused(events) if isinstance(command, unheard)] == []


def commands_while_switching(events: list[Event]) -> list[Command]:
    def advance(history: tuple[Conversation, list[Command]], event: Event) -> tuple[Conversation, list[Command]]:
        state, commands = step(history[0], event)
        switching = history[0].switching is not None and state.switching is not None
        return state, [*history[1], *(commands if switching else ())]

    return reduce(advance, events, (START, list[Command]()))[1]


@given(st.lists(EVENTS, max_size=50))
def test_nothing_is_acknowledged_or_said_while_the_transport_switches(events: list[Event]) -> None:
    unsaid = Acknowledge | PlayAcknowledgement | Synthesize | SayNotification | Announce
    assert [command for command in commands_while_switching(events) if isinstance(command, unsaid)] == []


@given(st.lists(EVENTS, max_size=50))
def test_no_failed_order_reaches_the_assistant_while_the_transport_switches(events: list[Event]) -> None:
    forwarded = [command for command in commands_while_switching(events) if isinstance(command, Forward)]
    assert [command for command in forwarded if command.failure is not None] == []


def orders_failed(events: list[Event]) -> list[tuple[str, str]]:
    return [(event.text, event.reason) for event in events if isinstance(event, OrderFailed)]


def failures_told(events: list[Event]) -> list[tuple[str, str | None]]:
    told = [command for command in commands_from(START, events) if isinstance(command, Forward)]
    return [(command.text, command.failure) for command in told if command.failure is not None]


def failures_kept(events: list[Event]) -> list[tuple[str, str | None]]:
    kept = reduce(lambda state, event: step(state, event)[0], events, START).failures
    return [(command.text, command.failure) for command in kept]


@given(st.lists(EVENTS.filter(lambda event: not isinstance(event, ConversationEnded | PauseAsked)), max_size=50))
def test_every_order_that_failed_is_told_once_in_its_order_or_waits_to_be(events: list[Event]) -> None:
    assert failures_told(events) + failures_kept(events) == orders_failed(events)


def switches(events: list[Event]) -> list[Command]:
    return [
        command for command in commands_from(START, events) if isinstance(command, PauseListening | ResumeListening)
    ]


@given(st.lists(EVENTS, max_size=50))
def test_the_listening_pauses_and_resumes_by_turns(events: list[Event]) -> None:
    told = switches(events)
    assert told == ([PauseListening(), ResumeListening()] * len(told))[: len(told)]


def orders_ran(events: list[Event]) -> list[RanOrder]:
    return [RanOrder(text=event.text, at=event.ran_at) for event in events if isinstance(event, OrderRan)]


def orders_told(events: list[Event]) -> list[RanOrder]:
    return [ran for command in commands_from(START, events) if isinstance(command, Forward) for ran in command.ran]


@given(st.lists(EVENTS.filter(lambda event: not isinstance(event, ConversationEnded)), max_size=50))
def test_every_order_that_ran_is_told_once_in_its_order_or_waits_to_be(events: list[Event]) -> None:
    waiting = list(reduce(lambda state, event: step(state, event)[0], events, START).untold)
    assert orders_told(events) + waiting == orders_ran(events)


def acknowledged_otherwise(events: list[Event]) -> list[Event]:
    def advance(history: tuple[Conversation, list[Event]], event: Event) -> tuple[Conversation, list[Event]]:
        state, commands = step(history[0], event)
        played = any(isinstance(command, PlayAcknowledgement) for command in commands)
        expected = isinstance(event, AcknowledgementReady) or (isinstance(event, Transcribed) and event.noise)
        return state, [*history[1], *((event,) if played and not expected else ())]

    return reduce(advance, events, (START, list[Event]()))[1]


@given(st.lists(EVENTS, max_size=50))
def test_an_acknowledgement_plays_only_once_ready_or_again_after_a_noise(events: list[Event]) -> None:
    assert acknowledged_otherwise(events) == []


@given(st.lists(EVENTS, max_size=50), MOMENTS)
def test_a_cut_by_a_program_leaves_no_phrase_to_finish(events: list[Event], at: float) -> None:
    assert step(state_after(events), CutAsked(at=at))[0].uninterruptible == ()


WORDS = st.from_regex(r"[A-Za-z0-9][A-Za-z0-9']{0,7}[,.?!]?", fullmatch=True)


def phrase(most: int, least: int) -> st.SearchStrategy[str]:
    return st.lists(WORDS, min_size=least, max_size=most).map(" ".join)


def answered_after(text: str) -> bool:
    words = Transcribed(
        ordered=None, text=text, at=0.0, noise=False, stops=False, answered=True, approving=False, confirming=False
    )
    return step(START, words)[0].answered


@given(phrase(most=20, least=START.answered_most_words + 1))
def test_words_longer_than_the_limit_are_never_answered_by_their_acknowledgement(text: str) -> None:
    assert not answered_after(text)


@given(phrase(most=START.answered_most_words, least=1))
def test_words_within_the_limit_of_a_route_that_answers_are_answered(text: str) -> None:
    assert answered_after(text)


@given(phrase(most=START.answered_most_words, least=1), st.sampled_from(("?", "!", "…", "-")))
def test_a_mark_standing_alone_is_no_word(text: str, mark: str) -> None:
    assert answered_after(f"{text} {mark}")


def goodbye_heard(start: Conversation) -> Conversation:
    return reduce(
        lambda state, event: step(state, event)[0],
        (
            Asked(sentences=("See you tomorrow.",), ending=True),
            Voiced(ticket=0, pcm=b"", duration=1.0, at=0.0),
            Synthesized(ticket=0, at=0.0),
            Voiced(ticket=1, pcm=b"", duration=1.0, at=0.0),
            Synthesized(ticket=1, at=0.0),
        ),
        start,
    )


def leaves(commands: tuple[Command, ...]) -> int:
    return sum(1 for command in commands if isinstance(command, Leave) and command.confirmed)


def yeses(events: list[Event]) -> int:
    return sum(1 for event in events if isinstance(event, Transcribed) and event.confirming and not event.noise)


def test_a_goodbye_heard_through_waits_for_the_speakers_yes() -> None:
    assert goodbye_heard(START).confirmation == Confirmation(awaited=0, lapsed=False)


@given(st.lists(EVENTS, max_size=50))
def test_every_flag_stays_a_boolean_through_a_goodbye(events: list[Event]) -> None:
    assert not_booleans(states_from(goodbye_heard(START), events)) == []


@given(st.lists(EVENTS, max_size=50))
def test_a_wait_ticket_is_never_reused_after_a_goodbye(events: list[Event]) -> None:
    tickets = wait_tickets(commands_from(goodbye_heard(START), events))
    assert len(tickets) == len(set(tickets))


@given(st.lists(EVENTS, max_size=50))
def test_the_bridge_never_leaves_without_a_yes_the_speaker_said(events: list[Event]) -> None:
    assert leaves(commands_of(events)) <= yeses(events)


@given(st.lists(EVENTS, max_size=50))
def test_a_wait_for_a_yes_never_leaves_without_a_yes_the_speaker_said(events: list[Event]) -> None:
    assert leaves(commands_from(goodbye_heard(START), events)) <= yeses(events)


def settled_waits(commands: tuple[Command, ...]) -> int:
    return leaves(commands) + sum(1 for command in commands if isinstance(command, KeepSession))


def waits(commands: tuple[Command, ...]) -> int:
    return sum(1 for command in commands if isinstance(command, AwaitConfirmation))


def goodbyes_said(events: list[Event]) -> int:
    return sum(1 for event in events if isinstance(event, Asked) and event.ending)


@given(st.lists(EVENTS, max_size=50))
def test_each_goodbye_ends_the_session_or_keeps_it_at_most_once(events: list[Event]) -> None:
    assert settled_waits(commands_of(events)) <= goodbyes_said(events)


@given(st.lists(EVENTS, max_size=50))
def test_a_wait_for_a_yes_is_asked_only_after_a_goodbye(events: list[Event]) -> None:
    assert waits(commands_of(events)) <= goodbyes_said(events)
