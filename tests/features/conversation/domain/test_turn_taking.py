from dataclasses import replace
from datetime import UTC, datetime
from functools import reduce

from aican.features.conversation.domain.end_of_turn import Combination, EndOfTurn
from aican.features.conversation.domain.turn_taking import (
    Acknowledge,
    AcknowledgementReady,
    AgentsChanged,
    AnswerLasted,
    Asked,
    AssistantBusy,
    AssistantIdle,
    AwaitAnswer,
    AwaitClipBack,
    AwaitConfirmation,
    AwaitExpiry,
    AwaitHold,
    AwaitSilence,
    CancelSynthesis,
    ClipBackDue,
    ClipStopAsked,
    Command,
    Conversation,
    ConversationEnded,
    CutAsked,
    Ending,
    Event,
    Forward,
    HoldLasted,
    Interjected,
    Leave,
    Notification,
    NotificationAsked,
    NotificationExpired,
    NotificationVoiced,
    OrderFailed,
    Ordering,
    PauseAsked,
    Paused,
    PauseListening,
    Play,
    PlaybackPaused,
    PlaybackResumed,
    RanOrder,
    Rebuilt,
    Recording,
    ResumeAsked,
    ResumeListening,
    RunOrder,
    Scheduled,
    SetClipAside,
    SilenceLasted,
    SoundDismissed,
    SpeechEnded,
    SpeechStarted,
    StopClip,
    StopHoldMusic,
    StopPlaying,
    Streaming,
    Synthesis,
    SynthesisFailed,
    Synthesize,
    Synthesized,
    TakeRebuilt,
    Transcribed,
    TransportSwitchAsked,
    TurnOver,
    TurnSettings,
    Uninterruptible,
    Voiced,
    VoiceDetected,
    VoiceLoading,
    VoiceNotification,
    VoiceReady,
    WarnVoiceLost,
    new_conversation,
    step,
    unspoken,
)


def settled(seconds: float) -> EndOfTurn:
    return EndOfTurn(rules=(), combine=Combination.FIRST_WINS, settle=seconds)


AT_ONCE = settled(0.0)


def plain_words(text: str, *, at: float) -> Transcribed:
    return Transcribed(
        ordered=None, text=text, at=at, noise=False, stops=False, answered=False, approving=False, confirming=False
    )


LATER = 100.0
FIRST = "First sentence, long enough."
SECOND = "Second sentence, long enough."
SOUND = b"\x01\x00" * 48000


def voice(*, ticket: int, pcm: bytes, duration: float, at: float) -> tuple[Event, Event]:
    return Voiced(ticket=ticket, pcm=pcm, duration=duration, at=at), Synthesized(ticket=ticket, at=at)


HEARD = voice(ticket=0, pcm=SOUND, duration=1.0, at=0.5)


type History = tuple[Conversation, tuple[Command, ...]]


def advance(history: History, event: Event) -> History:
    state, commands = step(history[0], event)
    return state, (*history[1], *commands)


def converse(*events: Event) -> History:
    return reduce(
        advance,
        events,
        (
            new_conversation(
                voice_ready=True,
                unanswered=(),
                settings=TurnSettings(
                    end_of_turn=AT_ONCE, hold_music_delay=0.0, unanswered_after=0.0, answered_most_words=5
                ),
                ending=Ending(question=(), within=0.0),
            ),
            (),
        ),
    )


def state_after(*events: Event) -> Conversation:
    return converse(*events)[0]


def commands_of(*events: Event) -> tuple[Command, ...]:
    return converse(*events)[1]


def last_commands(*events: Event) -> tuple[Command, ...]:
    return step(state_after(*events[:-1]), events[-1])[1]


def test_asking_starts_synthesizing_the_first_sentence() -> None:
    assert commands_of(Asked(sentences=(FIRST, SECOND), ending=False)) == (Synthesize(ticket=0, sentence=FIRST),)


def test_the_first_piece_of_a_voice_is_played() -> None:
    assert Play(pcm=SOUND, clip=False) in last_commands(
        Asked(sentences=(FIRST,), ending=False), Voiced(ticket=0, pcm=SOUND, duration=1.0, at=10.0)
    )


def test_the_next_sentence_is_synthesized_once_the_previous_one_is_ready() -> None:
    assert Synthesize(ticket=1, sentence=SECOND) in last_commands(
        Asked(sentences=(FIRST, SECOND), ending=False), *voice(ticket=0, pcm=SOUND, duration=1.0, at=10.0)
    )


def test_a_failed_synthesis_moves_on_to_the_next_sentence() -> None:
    assert last_commands(Asked(sentences=(FIRST, SECOND), ending=False), SynthesisFailed(ticket=0)) == (
        WarnVoiceLost(),
        Synthesize(ticket=1, sentence=SECOND),
    )


def test_noise_after_an_interruption_only_resumes_speaking() -> None:
    assert last_commands(
        Asked(sentences=(FIRST,), ending=False),
        *HEARD,
        VoiceDetected(at=1.0),
        Transcribed(
            ordered=None,
            text="Thank you.",
            at=LATER,
            noise=True,
            stops=False,
            answered=False,
            approving=False,
            confirming=False,
        ),
    ) == (Synthesize(ticket=1, sentence=FIRST),)


def test_repeated_interruptions_keep_the_first_saved_sentences() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            VoiceDetected(at=1.1),
            Transcribed(
                ordered=None,
                text="Thank you.",
                at=LATER,
                noise=True,
                stops=False,
                answered=False,
                approving=False,
                confirming=False,
            ),
        )
    ) == (FIRST,)


def test_interrupting_mid_playback_resumes_the_sentence_being_played() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *voice(ticket=0, pcm=SOUND, duration=2.0, at=100.0),
            VoiceDetected(at=101.0),
            Transcribed(
                ordered=None,
                text="",
                at=LATER,
                noise=True,
                stops=False,
                answered=False,
                approving=False,
                confirming=False,
            ),
        )
    ) == (FIRST,)


def test_finished_sentences_are_not_resumed() -> None:
    assert (
        unspoken(
            state_after(
                Asked(sentences=(FIRST,), ending=False),
                *voice(ticket=0, pcm=SOUND, duration=1.0, at=100.0),
                VoiceDetected(at=105.0),
                Transcribed(
                    ordered=None,
                    text="",
                    at=LATER,
                    noise=True,
                    stops=False,
                    answered=False,
                    approving=False,
                    confirming=False,
                ),
            )
        )
        == ()
    )


def test_a_reply_asked_during_an_interruption_waits_behind_the_reply_it_cut() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            Asked(sentences=(SECOND,), ending=False),
            VoiceDetected(at=1.5),
            Transcribed(
                ordered=None,
                text="Thank you.",
                at=LATER,
                noise=True,
                stops=False,
                answered=False,
                approving=False,
                confirming=False,
            ),
        )
    ) == (FIRST, SECOND)


def test_repeated_interruptions_do_not_duplicate_the_sentence_being_synthesized() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            VoiceDetected(at=1.1),
            Transcribed(
                ordered=None,
                text="",
                at=LATER,
                noise=True,
                stops=False,
                answered=False,
                approving=False,
                confirming=False,
            ),
        )
    ) == (FIRST,)


def test_a_synthesis_finished_after_an_interruption_is_not_played() -> None:
    assert (
        last_commands(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            Voiced(ticket=0, pcm=SOUND, duration=1.0, at=2.0),
        )
        == ()
    )


def test_a_synthesis_failed_after_an_interruption_changes_nothing() -> None:
    assert (
        last_commands(Asked(sentences=(FIRST,), ending=False), *HEARD, VoiceDetected(at=1.0), SynthesisFailed(ticket=0))
        == ()
    )


def test_voice_exactly_when_the_last_sentence_ends_does_not_interrupt() -> None:
    assert (
        last_commands(
            Asked(sentences=(FIRST,), ending=False),
            *voice(ticket=0, pcm=SOUND, duration=1.0, at=100.0),
            VoiceDetected(at=101.0),
        )
        == ()
    )


def test_a_late_synthesis_is_not_played_while_another_one_is_under_way() -> None:
    assert (
        last_commands(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            Transcribed(
                ordered=None,
                text="",
                at=LATER,
                noise=True,
                stops=False,
                answered=False,
                approving=False,
                confirming=False,
            ),
            Voiced(ticket=0, pcm=SOUND, duration=1.0, at=2.0),
        )
        == ()
    )


def test_a_sentence_ending_exactly_at_an_interruption_is_not_saved() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST, SECOND), ending=False),
            *voice(ticket=0, pcm=SOUND, duration=1.0, at=100.0),
            VoiceDetected(at=101.0),
            Transcribed(
                ordered=None,
                text="",
                at=LATER,
                noise=True,
                stops=False,
                answered=False,
                approving=False,
                confirming=False,
            ),
        )
    ) == (SECOND,)


def test_a_sentence_playing_at_an_interruption_is_saved_only_once() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *voice(ticket=0, pcm=SOUND, duration=2.0, at=100.0),
            VoiceDetected(at=101.0),
            VoiceDetected(at=101.5),
            Transcribed(
                ordered=None,
                text="",
                at=LATER,
                noise=True,
                stops=False,
                answered=False,
                approving=False,
                confirming=False,
            ),
        )
    ) == (FIRST,)


def forwarded(*events: Event) -> tuple[Forward, ...]:
    return tuple(command for command in commands_of(*events) if isinstance(command, Forward))


def interruptions(*events: Event) -> list[bool]:
    return [forward.interrupted for forward in forwarded(*events)]


def pieces(*events: Event) -> list[int]:
    return [forward.pieces for forward in forwarded(*events)]


def test_speech_after_a_resumed_reply_is_not_marked_as_an_interruption() -> None:
    assert interruptions(
        Asked(sentences=(FIRST,), ending=False),
        *HEARD,
        VoiceDetected(at=1.0),
        Transcribed(
            ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False, confirming=False
        ),
        Transcribed(
            ordered=None,
            text="Yes.",
            at=LATER,
            approving=True,
            confirming=False,
            noise=False,
            stops=False,
            answered=False,
        ),
        SilenceLasted(ticket=0, at=2.0),
    ) == [False]


def test_a_resumed_reply_is_not_resumed_twice() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            Transcribed(
                ordered=None,
                text="",
                at=LATER,
                noise=True,
                stops=False,
                answered=False,
                approving=False,
                confirming=False,
            ),
            Transcribed(
                ordered=None,
                text="",
                at=LATER,
                noise=True,
                stops=False,
                answered=False,
                approving=False,
                confirming=False,
            ),
        )
    ) == (FIRST,)


def test_words_after_a_forwarded_interruption_are_not_marked_as_an_interruption() -> None:
    assert interruptions(
        Asked(sentences=(FIRST,), ending=False),
        *HEARD,
        VoiceDetected(at=1.0),
        plain_words("Wait.", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
        plain_words("Again.", at=LATER),
        SilenceLasted(ticket=2, at=3.0),
    ) == [True, False]


def test_a_forward_counts_the_pieces_it_joins() -> None:
    assert pieces(
        plain_words("I would like...", at=LATER),
        plain_words("a ticket.", at=LATER),
        SilenceLasted(ticket=1, at=2.0),
    ) == [2]


def test_a_transcript_without_its_start_does_not_hide_words_still_being_said() -> None:
    assert (
        forwarded(
            plain_words("I would like...", at=LATER),
            SpeechStarted(at=1.0),
            SpeechStarted(at=2.0),
            plain_words("a ticket.", at=LATER),
            SilenceLasted(ticket=1, at=3.0),
        )
        == ()
    )


def test_a_reply_dropped_by_speech_never_comes_back() -> None:
    assert (
        unspoken(
            state_after(
                Asked(sentences=(FIRST,), ending=False),
                *HEARD,
                VoiceDetected(at=1.0),
                plain_words("Wait.", at=LATER),
                Transcribed(
                    ordered=None,
                    text="",
                    at=LATER,
                    noise=True,
                    stops=False,
                    answered=False,
                    approving=False,
                    confirming=False,
                ),
            )
        )
        == ()
    )


def test_a_reply_dropped_by_speech_does_not_come_back_after_a_later_noise() -> None:
    assert (
        unspoken(
            state_after(
                Asked(sentences=(FIRST,), ending=False),
                *HEARD,
                VoiceDetected(at=1.0),
                plain_words("Wait.", at=LATER),
                SilenceLasted(ticket=0, at=2.0),
                VoiceDetected(at=3.0),
                Transcribed(
                    ordered=None,
                    text="",
                    at=LATER,
                    noise=True,
                    stops=False,
                    answered=False,
                    approving=False,
                    confirming=False,
                ),
            )
        )
        == ()
    )


def test_a_silence_heard_twice_forwards_the_words_once() -> None:
    assert (
        len(
            forwarded(
                plain_words("Hello.", at=LATER),
                SilenceLasted(ticket=0, at=2.0),
                SilenceLasted(ticket=0, at=2.0),
            )
        )
        == 1
    )


def test_the_silence_is_counted_from_the_end_of_the_voice() -> None:
    assert last_commands(
        SpeechStarted(at=1.0),
        SpeechEnded(at=3.0, turn_probability=None),
        plain_words("Hello.", at=LATER),
    ) == (AwaitSilence(ticket=0, until=3.0, lasting=0.0),)


def test_a_dismissed_sound_does_not_move_the_end_of_the_voice() -> None:
    assert last_commands(
        SpeechStarted(at=1.0),
        SpeechEnded(at=3.0, turn_probability=None),
        plain_words("Hello.", at=LATER),
        SpeechStarted(at=3.5),
        SoundDismissed(),
    ) == (AwaitSilence(ticket=1, until=3.0, lasting=0.0),)


THIRD = "Third sentence, long enough."


def announced(*events: Event) -> tuple[Event, ...]:
    return (
        Asked(sentences=("Looking.",), ending=False),
        *voice(ticket=0, pcm=SOUND, duration=0.5, at=0.0),
        AssistantBusy(at=0.0),
        *events,
    )


def test_the_hold_music_is_stopped_only_once() -> None:
    assert StopHoldMusic() not in last_commands(
        *announced(
            HoldLasted(ticket=0),
            Asked(sentences=(FIRST,), ending=False),
            *voice(ticket=1, pcm=SOUND, duration=1.0, at=10.0),
            Asked(sentences=(SECOND,), ending=False),
            *voice(ticket=2, pcm=SOUND, duration=1.0, at=20.0),
        )
    )


def test_the_hold_music_starts_only_once_for_a_wait() -> None:
    assert last_commands(*announced(HoldLasted(ticket=0), HoldLasted(ticket=0))) == ()


def test_words_forwarded_while_claude_works_bring_the_hold_music_back_at_once() -> None:
    assert AwaitHold(ticket=2, after=0.0) in last_commands(
        *announced(
            plain_words("And the logs too.", at=LATER),
            SilenceLasted(ticket=1, at=2.0),
        )
    )


def test_the_speaker_talking_after_the_announcement_cancels_the_coming_hold_music() -> None:
    assert last_commands(*announced(VoiceDetected(at=2.0), HoldLasted(ticket=0))) == ()


def test_words_before_the_goodbye_is_voiced_keep_the_session_going() -> None:
    assert not any(
        isinstance(command, Leave)
        for command in last_commands(
            Asked(sentences=("Goodbye.",), ending=True),
            plain_words("Wait.", at=LATER),
            SilenceLasted(ticket=0, at=1.0),
            *voice(ticket=0, pcm=SOUND, duration=1.0, at=2.0),
        )
    )


def test_words_drop_every_sentence_of_the_reply_they_cut() -> None:
    assert (
        unspoken(
            state_after(
                Asked(sentences=(FIRST, SECOND, THIRD), ending=False),
                *HEARD,
                VoiceDetected(at=1.0),
                plain_words("Wait.", at=LATER),
            )
        )
        == ()
    )


def test_a_reply_after_an_interruption_is_scheduled_after_its_own_start() -> None:
    assert AwaitHold(ticket=2, after=1.0) in last_commands(
        Asked(sentences=(FIRST,), ending=False),
        *HEARD,
        VoiceDetected(at=1.0),
        plain_words("Wait.", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
        Asked(sentences=("Looking.",), ending=False),
        *voice(ticket=1, pcm=SOUND, duration=1.0, at=1.25),
    )


def test_a_reply_arriving_after_an_interruption_waits_for_the_speakers_words() -> None:
    assert (
        last_commands(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            Asked(sentences=(SECOND,), ending=False),
        )
        == ()
    )


def test_a_reply_heard_before_the_speakers_words_does_not_make_the_next_one_cuttable() -> None:
    assert StopPlaying(heard_at=3.0) not in last_commands(
        Asked(sentences=(FIRST,), ending=False),
        *HEARD,
        plain_words("And then?", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
        Asked(sentences=(SECOND,), ending=False),
        VoiceDetected(at=3.0),
    )


def test_stopping_the_hold_music_leaves_it_off() -> None:
    assert (
        state_after(
            *announced(
                HoldLasted(ticket=0),
                Asked(sentences=(FIRST,), ending=False),
                *voice(ticket=1, pcm=SOUND, duration=1.0, at=10.0),
                AssistantIdle(),
            )
        ).holding
        is False
    )


def test_forwarding_the_words_leaves_the_bridge_no_longer_hearing_and_the_next_reply_unheard() -> None:
    state = state_after(
        Asked(sentences=(FIRST,), ending=False),
        *HEARD,
        plain_words("Hello.", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
    )
    assert (state.hearing, state.reply_heard) == (False, False)


PATIENT = new_conversation(
    voice_ready=True,
    unanswered=(),
    settings=TurnSettings(end_of_turn=settled(1.25), hold_music_delay=2.0, unanswered_after=0.0, answered_most_words=5),
    ending=Ending(question=(), within=0.0),
)


def patient_commands(*events: Event) -> tuple[Command, ...]:
    return reduce(advance, events, (PATIENT, ()))[1]


def test_the_silence_lasts_the_settle_after_the_end_of_the_voice() -> None:
    assert patient_commands(
        SpeechStarted(at=1.0),
        SpeechEnded(at=3.0, turn_probability=None),
        plain_words("Hello.", at=LATER),
    )[-1] == (AwaitSilence(ticket=0, until=4.25, lasting=1.25))


def test_the_whole_settle_is_awaited_when_the_end_of_the_voice_is_unknown() -> None:
    assert patient_commands(plain_words("Hello.", at=LATER)) == (AwaitSilence(ticket=0, until=None, lasting=1.25),)


def test_the_hold_music_waits_its_delay_after_the_reply() -> None:
    assert patient_commands(
        AssistantBusy(at=0.0),
        Asked(sentences=("Looking.",), ending=False),
        *voice(ticket=0, pcm=SOUND, duration=0.5, at=0.0),
    )[-1] == AwaitHold(ticket=1, after=2.5)


def test_a_stop_drops_the_sentences_still_waiting_for_their_voice() -> None:
    assert (
        unspoken(
            state_after(
                Asked(sentences=(FIRST, SECOND, "Third."), ending=False),
                *HEARD,
                Transcribed(
                    ordered=None,
                    text="Stop.",
                    at=1.0,
                    stops=True,
                    noise=False,
                    answered=False,
                    approving=False,
                    confirming=False,
                ),
            )
        )
        == ()
    )


def test_words_given_to_a_silent_claude_bring_the_music_after_its_delay_alone() -> None:
    assert AwaitHold(ticket=1, after=0.0) in last_commands(
        plain_words("Where are we?", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
    )


def test_words_given_after_claude_s_voice_ended_bring_the_music_after_its_delay_alone() -> None:
    assert AwaitHold(ticket=1, after=0.0) in last_commands(
        Asked(sentences=(FIRST,), ending=False),
        *voice(ticket=0, pcm=SOUND, duration=1.0, at=0.0),
        plain_words("And then?", at=LATER),
        SilenceLasted(ticket=0, at=5.0),
    )


def piece(ticket: int, at: float, duration: float = 1.0) -> Voiced:
    return Voiced(ticket=ticket, pcm=SOUND, duration=duration, at=at)


def ends_of_playing(*events: Event) -> list[float]:
    return [scheduled.ends_at for scheduled in state_after(*events).playing]


def test_a_later_piece_of_a_voice_is_played_too() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=False), piece(0, at=10.0), piece(0, at=10.5)) == (
        Play(pcm=SOUND, clip=False),
    )


def test_a_later_piece_plays_after_the_pieces_before_it() -> None:
    assert ends_of_playing(
        Asked(sentences=(FIRST,), ending=False), piece(0, at=10.0), piece(0, at=10.5), Synthesized(ticket=0, at=11.0)
    ) == [12.0]


def test_a_piece_arriving_after_the_voice_ran_out_plays_from_its_arrival() -> None:
    assert ends_of_playing(
        Asked(sentences=(FIRST,), ending=False), piece(0, at=10.0), piece(0, at=15.0), Synthesized(ticket=0, at=15.0)
    ) == [16.0]


def syntheses_ordered(commands: tuple[Command, ...]) -> list[Synthesize]:
    return [command for command in commands if isinstance(command, Synthesize)]


def test_the_next_sentence_waits_for_the_whole_voice_of_the_one_before() -> None:
    assert syntheses_ordered(last_commands(Asked(sentences=(FIRST, SECOND), ending=False), piece(0, at=1.0))) == []


def test_a_piece_of_a_voice_no_longer_awaited_is_not_played() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=False), piece(5, at=1.0)) == ()


def test_the_end_of_a_voice_no_longer_awaited_changes_nothing() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=False), Synthesized(ticket=5, at=1.0)) == ()


def test_a_voice_that_ends_without_a_piece_is_skipped_for_the_next_sentence() -> None:
    assert last_commands(Asked(sentences=(FIRST, SECOND), ending=False), Synthesized(ticket=0, at=1.0)) == (
        Synthesize(ticket=1, sentence=SECOND),
    )


def test_an_interruption_cancels_the_synthesis_under_way() -> None:
    assert last_commands(Asked(sentences=(FIRST, SECOND), ending=False), *HEARD, VoiceDetected(at=1.0)) == (
        CancelSynthesis(ticket=1),
        StopPlaying(heard_at=1.0),
    )


def test_an_interruption_cancels_a_voice_still_arriving() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=False), piece(0, at=0.5), VoiceDetected(at=1.0)) == (
        CancelSynthesis(ticket=0),
        StopPlaying(heard_at=1.0),
    )


def test_an_interruption_saves_the_sentence_whose_voice_was_still_arriving() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST, SECOND), ending=False),
            piece(0, at=0.5),
            VoiceDetected(at=1.0),
            Transcribed(
                ordered=None,
                text="",
                at=LATER,
                noise=True,
                stops=False,
                answered=False,
                approving=False,
                confirming=False,
            ),
        )
    ) == (FIRST, SECOND)


def test_a_stop_cancels_the_synthesis_under_way() -> None:
    assert CancelSynthesis(ticket=0) in last_commands(
        Asked(sentences=(FIRST,), ending=False),
        piece(0, at=0.5),
        Transcribed(
            ordered=None,
            text="Stop.",
            at=1.0,
            stops=True,
            noise=False,
            answered=False,
            approving=False,
            confirming=False,
        ),
    )


def test_a_first_piece_ready_while_the_speaker_talks_cancels_its_synthesis() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=False), VoiceDetected(at=0.0), piece(0, at=0.5)) == (
        CancelSynthesis(ticket=0),
    )


def test_a_later_piece_plays_while_words_of_approval_heard_over_it_are_transcribed() -> None:
    assert last_commands(
        Asked(sentences=(FIRST,), ending=False),
        piece(0, at=0.0),
        Transcribed(
            ordered=None,
            text="Yes.",
            at=LATER,
            approving=True,
            confirming=False,
            noise=False,
            stops=False,
            answered=False,
        ),
        piece(0, at=0.5),
    ) == (Play(pcm=SOUND, clip=False),)


def test_a_goodbye_failing_partway_asks_to_confirm_once_what_was_voiced_has_played() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=True), piece(0, at=10.0), SynthesisFailed(ticket=0)) == (
        WarnVoiceLost(),
        AwaitConfirmation(ticket=0, until=11.0),
    )


def test_a_voice_failing_partway_moves_on_to_the_next_sentence() -> None:
    assert last_commands(
        Asked(sentences=(FIRST, SECOND), ending=False), piece(0, at=10.0), SynthesisFailed(ticket=0)
    ) == (
        WarnVoiceLost(),
        Synthesize(ticket=1, sentence=SECOND),
    )


def test_a_first_piece_ready_while_the_speaker_talks_puts_its_sentence_back_once() -> None:
    assert unspoken(state_after(Asked(sentences=(FIRST,), ending=False), VoiceDetected(at=0.0), piece(0, at=0.5))) == (
        FIRST,
    )


def test_a_sentence_whose_voice_has_played_is_forgotten_when_the_next_one_starts() -> None:
    assert ends_of_playing(
        Asked(sentences=(FIRST, SECOND), ending=False),
        piece(0, at=10.0),
        Synthesized(ticket=0, at=10.0),
        piece(1, at=20.0),
        Synthesized(ticket=1, at=20.0),
    ) == [21.0]


UNANSWERED = new_conversation(
    voice_ready=True,
    unanswered=("Claude is not answering.",),
    settings=TurnSettings(end_of_turn=AT_ONCE, hold_music_delay=0.0, unanswered_after=10.0, answered_most_words=5),
    ending=Ending(question=(), within=0.0),
)


def unanswered_history(*events: Event) -> History:
    return reduce(advance, events, (UNANSWERED, ()))


def test_the_wait_for_an_answer_takes_the_ticket_after_the_hold_music() -> None:
    assert unanswered_history(
        plain_words("Where are we?", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
    )[1][-1] == (AwaitAnswer(ticket=2, after=10.0))


def test_words_said_after_a_wait_for_an_answer_take_the_next_ticket() -> None:
    assert unanswered_history(
        plain_words("Where are we?", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
        plain_words("And the logs.", at=LATER),
    )[1][-1] == AwaitSilence(ticket=3, until=None, lasting=0.0)


def test_a_claude_code_that_never_answered_is_no_longer_working() -> None:
    assert (
        unanswered_history(
            plain_words("Where are we?", at=LATER),
            SilenceLasted(ticket=0, at=2.0),
            AnswerLasted(ticket=2),
        )[0].working
        is False
    )


def test_a_voice_coming_after_a_lost_one_is_no_longer_lost() -> None:
    assert (
        state_after(
            Asked(sentences=(FIRST, SECOND), ending=False), SynthesisFailed(ticket=0), piece(1, at=10.0)
        ).voice_lost
        is False
    )


def test_noise_after_an_interruption_leaves_the_bridge_no_longer_hearing() -> None:
    assert (
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            Transcribed(
                ordered=None,
                text="Thank you.",
                at=LATER,
                noise=True,
                stops=False,
                answered=False,
                approving=False,
                confirming=False,
            ),
        ).hearing
        is False
    )


def test_speaking_after_a_word_of_approval_cuts_a_voice_still_arriving() -> None:
    assert StopPlaying(heard_at=LATER) in last_commands(
        Asked(sentences=(FIRST,), ending=False),
        piece(0, at=0.0),
        Transcribed(
            ordered=None,
            text="Yes.",
            at=0.5,
            approving=True,
            confirming=False,
            noise=False,
            stops=False,
            answered=False,
        ),
        VoiceDetected(at=LATER),
    )


def test_a_conversation_starts_silent_idle_and_with_the_rules_it_is_given() -> None:
    assert new_conversation(
        voice_ready=True,
        unanswered=("Claude is not answering.",),
        settings=TurnSettings(
            end_of_turn=settled(1.25), hold_music_delay=2.0, unanswered_after=10.0, answered_most_words=5
        ),
        ending=Ending(question=("Shall I end the session?",), within=8.0),
    ) == Conversation(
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
        at_work=0,
        work_ended=False,
        confirming=False,
        heard_from_claude_code=False,
        awaiting_answer=None,
        ending=False,
        confirmation=None,
        end_question=("Shall I end the session?",),
        confirm_within=8.0,
        announcing=None,
        voice_lost=False,
        end_of_turn=settled(1.25),
        hold_music_delay=2.0,
        unanswered=("Claude is not answering.",),
        unanswered_after=10.0,
        answered_most_words=5,
        interjected_until=0.0,
        uninterruptible=(),
        notifications=(),
        next_notification=0,
        rebuilt=False,
        ordering=False,
        untold=(),
        failures=(),
        held_since=None,
        voice_ready=True,
        loading=False,
        listening_paused=False,
        hung_up=False,
        aside=None,
        switching=None,
    )


def test_a_reply_after_a_cut_clip_plays_from_the_cut() -> None:
    assert state_after(
        plain_words("Where are we?", at=5.0),
        SilenceLasted(ticket=0, at=5.0),
        Interjected(duration=2.0, uninterruptible_for=0.0, at=5.0),
        CutAsked(at=6.0),
        Asked(sentences=(FIRST,), ending=False),
        Voiced(ticket=0, pcm=SOUND, duration=1.0, at=6.5),
    ).synthesizing == Synthesis(ticket=0, sentence=FIRST, ends_at=7.5)


def voiced_notifications(commands: tuple[Command, ...]) -> list[int]:
    return [command.ticket for command in commands if isinstance(command, VoiceNotification)]


def test_notifications_asked_one_after_the_other_get_tickets_that_follow() -> None:
    assert voiced_notifications(
        commands_of(
            NotificationAsked(sentence=FIRST, kind="timer", expires_after=60.0, uninterruptible_for=0.0),
            NotificationAsked(sentence=SECOND, kind="task", expires_after=600.0, uninterruptible_for=0.0),
        )
    ) == [0, 1]


def hold_tickets(commands: tuple[Command, ...]) -> list[int]:
    return [command.ticket for command in commands if isinstance(command, AwaitHold)]


def test_the_wait_after_a_wait_for_a_yes_takes_the_next_ticket() -> None:
    assert hold_tickets(
        last_commands(Asked(sentences=(FIRST,), ending=True), *HEARD, AgentsChanged(at_work=1, at=2.0))
    ) == [1]


def test_a_cut_during_a_goodbye_leaves_the_conversation_no_longer_ending() -> None:
    assert state_after(Asked(sentences=(FIRST,), ending=True), CutAsked(at=1.0)).ending is False


CLIP = Recording(name="a.wav", path="/clips/a.wav")
ARRIVING = (Asked(sentences=(CLIP,), ending=False), piece(0, at=0.0, duration=5.0), VoiceDetected(at=1.0))


def test_a_piece_of_a_clip_set_aside_still_arriving_plays_as_a_clip() -> None:
    assert last_commands(*ARRIVING, piece(0, at=2.0)) == (Play(pcm=SOUND, clip=True),)


def test_a_piece_of_a_clip_set_aside_lengthens_it() -> None:
    aside = state_after(*ARRIVING, piece(0, at=2.0, duration=2.0)).aside
    assert aside is not None
    assert aside.streaming == Streaming(ticket=0, sentence=CLIP, ends_at=7.0)


def test_a_clip_set_aside_that_has_arrived_waits_with_what_follows_it() -> None:
    aside = state_after(*ARRIVING, Synthesized(ticket=0, at=2.0)).aside
    assert aside is not None
    assert (aside.streaming, aside.playing) == (None, (Scheduled(sentence=CLIP, ends_at=5.0),))


def test_a_clip_set_aside_that_fails_to_arrive_is_dropped_from_it() -> None:
    aside = state_after(*ARRIVING, SynthesisFailed(ticket=0)).aside
    assert aside is not None
    assert aside.streaming is None


def test_a_pause_of_the_mix_while_a_clip_is_set_aside_moves_nothing() -> None:
    assert state_after(*ARRIVING, PlaybackPaused(at=1.5)).held_since is None


def test_a_wait_for_the_clip_that_is_no_longer_awaited_does_nothing() -> None:
    noise = Transcribed(
        ordered=None, text="", at=1.5, noise=True, stops=False, answered=False, approving=False, confirming=False
    )
    assert last_commands(*ARRIVING, noise, ClipBackDue(ticket=99, at=2.0)) == ()


def test_a_wait_for_the_clip_without_any_clip_set_aside_does_nothing() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=False), ClipBackDue(ticket=0, at=2.0)) == ()


def test_stopping_a_clip_set_aside_still_arriving_abandons_its_reading() -> None:
    assert last_commands(*ARRIVING, ClipStopAsked(at=2.0)) == (CancelSynthesis(ticket=0), StopClip())


def test_words_heard_over_a_clip_without_a_voice_detected_first_do_not_stop_it() -> None:
    commands = last_commands(
        Asked(sentences=(CLIP,), ending=False),
        *voice(ticket=0, pcm=SOUND, duration=10.0, at=0.0),
        plain_words("Hi.", at=1.0),
    )
    assert not any(isinstance(command, StopPlaying) for command in commands)


def test_a_sentence_already_arriving_after_a_clip_set_aside_goes_on_arriving_in_the_aside() -> None:
    aside = state_after(
        Asked(sentences=(CLIP, FIRST), ending=False),
        *voice(ticket=0, pcm=SOUND, duration=10.0, at=0.0),
        piece(1, at=0.5),
        VoiceDetected(at=1.0),
    ).aside
    assert aside is not None
    assert (aside.playing, aside.streaming) == (
        (Scheduled(sentence=CLIP, ends_at=10.0),),
        Streaming(ticket=1, sentence=FIRST, ends_at=11.0),
    )


def ordered(text: str, *, at: float) -> Transcribed:
    return Transcribed(
        ordered=Ordering.NAMED,
        text=text,
        at=at,
        noise=False,
        stops=False,
        answered=False,
        approving=False,
        confirming=False,
    )


AN_ORDER_RAN = (ordered("Pause the music.", at=5.0), SilenceLasted(ticket=0, at=5.0))
WORDS_AFTER = (plain_words("Hello.", at=6.0), SilenceLasted(ticket=1, at=6.0))
WORDS_FORWARDED = (plain_words("Hello.", at=6.0), SilenceLasted(ticket=0, at=6.0))
FORWARDED_ALONE = Forward(text="Hello.", interrupted=False, pieces=1, failure=None, ran=())


def test_words_after_an_order_reach_the_assistant_alone() -> None:
    assert FORWARDED_ALONE in commands_of(*AN_ORDER_RAN, *WORDS_AFTER)


def test_words_after_an_order_said_over_a_reply_do_not_reach_the_assistant_as_an_interruption() -> None:
    assert FORWARDED_ALONE in commands_of(
        Asked(sentences=(FIRST,), ending=False), *HEARD, VoiceDetected(at=1.0), *AN_ORDER_RAN, *WORDS_AFTER
    )


def test_the_same_silence_ending_twice_after_an_order_runs_nothing_more() -> None:
    assert last_commands(*AN_ORDER_RAN, SilenceLasted(ticket=0, at=5.0)) == ()


def test_a_rebuilt_voice_is_taken_at_once_after_an_order_ran() -> None:
    assert last_commands(*AN_ORDER_RAN, Rebuilt()) == (TakeRebuilt(),)


def test_an_order_that_ran_leaves_the_conversation_neither_hearing_nor_ordering() -> None:
    ran = state_after(*AN_ORDER_RAN)
    assert (ran.hearing, ran.ordering) == (False, False)


def test_no_work_ends_when_none_was_at_work() -> None:
    assert state_after(AgentsChanged(at_work=0, at=1.0)).work_ended is False


def test_the_end_of_the_last_work_is_no_longer_to_say_once_said() -> None:
    ended = (AgentsChanged(at_work=1, at=1.0), AgentsChanged(at_work=0, at=2.0), AssistantIdle())
    assert state_after(*ended).work_ended is False


def test_a_count_of_one_drops_the_announcement_still_waiting() -> None:
    waiting = (SpeechStarted(at=0.5), AgentsChanged(at_work=2, at=1.0), AgentsChanged(at_work=1, at=2.0))
    assert state_after(*waiting).announcing is None


def test_words_forwarded_after_a_reply_have_no_reply_yet() -> None:
    assert state_after(Asked(sentences=(FIRST,), ending=False), *WORDS_FORWARDED).replied is False


def test_a_failed_order_reaches_the_assistant_and_waits_for_its_answer() -> None:
    assert step(
        new_conversation(
            voice_ready=True,
            unanswered=(FIRST,),
            settings=TurnSettings(
                end_of_turn=AT_ONCE, hold_music_delay=0.0, unanswered_after=10.0, answered_most_words=5
            ),
            ending=Ending(question=(), within=0.0),
        ),
        OrderFailed(text="Pause the music.", reason="no player", at=5.0),
    )[1] == (
        Forward(text="Pause the music.", interrupted=False, pieces=1, failure="no player", ran=()),
        AwaitHold(ticket=0, after=0.0),
        AwaitAnswer(ticket=1, after=10.0),
    )


def test_an_order_said_while_the_bridge_interjects_does_not_stop_what_it_plays() -> None:
    commands = last_commands(
        Asked(sentences=(FIRST,), ending=False),
        *voice(ticket=0, pcm=SOUND, duration=3.0, at=0.0),
        Interjected(duration=5.0, uninterruptible_for=0.0, at=1.0),
        ordered("Pause the music.", at=5.0),
    )
    assert not any(isinstance(command, StopPlaying) for command in commands)


def test_a_voice_ready_is_no_longer_loading() -> None:
    loading = step(
        new_conversation(
            voice_ready=False,
            unanswered=(),
            settings=TurnSettings(
                end_of_turn=AT_ONCE, hold_music_delay=0.0, unanswered_after=0.0, answered_most_words=5
            ),
            ending=Ending(question=(), within=0.0),
        ),
        VoiceLoading(said=False),
    )[0]
    assert step(loading, VoiceReady(sentences=()))[0].loading is False


A_CLIP_PLAYS = (Asked(sentences=(CLIP,), ending=False), *voice(ticket=0, pcm=SOUND, duration=10.0, at=0.0))
WORDS_OVER_THE_CLIP = (VoiceDetected(at=1.0), plain_words("Louder.", at=5.0), SilenceLasted(ticket=0, at=5.0))


def answering(*events: Event) -> bool | None:
    aside = state_after(*events).aside
    return None if aside is None else aside.answering


def test_a_clip_set_aside_waits_for_no_answer_yet() -> None:
    assert answering(*A_CLIP_PLAYS, VoiceDetected(at=1.0)) is False


def test_a_clip_set_aside_waits_no_longer_for_an_answer_once_the_turn_is_over() -> None:
    assert answering(*A_CLIP_PLAYS, *WORDS_OVER_THE_CLIP, TurnOver()) is False


def test_a_clip_set_aside_waits_no_longer_for_an_assistant_gone_idle() -> None:
    assert answering(*A_CLIP_PLAYS, *WORDS_OVER_THE_CLIP, AssistantIdle()) is False


def test_a_clip_set_aside_comes_back_once_the_assistant_is_idle() -> None:
    assert last_commands(*A_CLIP_PLAYS, *WORDS_OVER_THE_CLIP, AssistantIdle()) == (AwaitClipBack(ticket=2, until=1.0),)


def unanswered_over_a_clip() -> Conversation:
    start = new_conversation(
        voice_ready=True,
        unanswered=(SECOND,),
        settings=TurnSettings(end_of_turn=AT_ONCE, hold_music_delay=0.0, unanswered_after=10.0, answered_most_words=5),
        ending=Ending(question=(), within=0.0),
    )
    return reduce(lambda state, event: step(state, event)[0], (*A_CLIP_PLAYS, *WORDS_OVER_THE_CLIP), start)


def test_a_clip_set_aside_waits_no_longer_for_an_assistant_that_does_not_answer() -> None:
    aside = step(unanswered_over_a_clip(), AnswerLasted(ticket=2))[0].aside
    assert aside is not None
    assert aside.answering is False


def test_a_stop_said_over_a_clip_set_aside_leaves_nothing_to_bring_back() -> None:
    stop = Transcribed(
        ordered=None, text="Stop.", at=5.0, noise=False, stops=True, answered=False, approving=False, confirming=False
    )
    assert state_after(*A_CLIP_PLAYS, VoiceDetected(at=1.0), stop).aside is None


def test_a_cut_by_a_program_leaves_no_clip_to_bring_back() -> None:
    assert state_after(*A_CLIP_PLAYS, VoiceDetected(at=1.0), CutAsked(at=5.0)).aside is None


def test_a_stop_said_over_a_clip_set_aside_still_arriving_abandons_its_reading() -> None:
    stop = Transcribed(
        ordered=None, text="Stop.", at=5.0, noise=False, stops=True, answered=False, approving=False, confirming=False
    )
    assert CancelSynthesis(ticket=0) in last_commands(*ARRIVING, stop)


def test_a_reply_asked_while_a_clip_set_aside_still_arrives_waits_for_the_speaker() -> None:
    assert unspoken(state_after(*ARRIVING, Asked(sentences=(FIRST,), ending=False))) == (FIRST,)


SECOND_CLIP = Recording(name="b.wav", path="/clips/b.wav")


def heard_whole(ticket: int, duration: float, at: float) -> tuple[Event, Event]:
    return voice(ticket=ticket, pcm=SOUND, duration=duration, at=at)


def test_a_clip_paused_before_the_speaker_talks_over_it_comes_back_from_its_pause() -> None:
    noise = Transcribed(
        ordered=None, text="", at=5.0, noise=True, stops=False, answered=False, approving=False, confirming=False
    )
    assert last_commands(*A_CLIP_PLAYS, PlaybackPaused(at=1.0), VoiceDetected(at=3.0), noise) == (
        AwaitClipBack(ticket=0, until=1.0),
    )


def test_a_clip_set_aside_takes_with_it_the_sentence_being_made_after_it() -> None:
    assert last_commands(
        Asked(sentences=(CLIP, FIRST), ending=False), *heard_whole(0, 10.0, 0.0), VoiceDetected(at=1.0)
    ) == (CancelSynthesis(ticket=1), SetClipAside(aside=True))


def test_a_clip_set_aside_still_arriving_goes_on_arriving() -> None:
    assert last_commands(
        Asked(sentences=(CLIP,), ending=False), piece(0, at=0.0, duration=5.0), VoiceDetected(at=1.0)
    ) == (SetClipAside(aside=True),)


def test_the_sentences_after_a_clip_set_aside_wait_for_it_alone() -> None:
    assert (
        unspoken(
            state_after(
                Asked(sentences=(CLIP, FIRST, SECOND), ending=False),
                *heard_whole(0, 10.0, 0.0),
                *WORDS_OVER_THE_CLIP,
                Asked(sentences=("Sure.",), ending=False),
                *heard_whole(2, 1.0, 5.0),
            )
        )
        == ()
    )


def test_the_hold_music_awaited_before_a_clip_is_set_aside_does_not_start() -> None:
    assert last_commands(AssistantBusy(at=0.0), *A_CLIP_PLAYS, VoiceDetected(at=1.0), HoldLasted(ticket=1)) == ()


def test_a_clip_paused_and_set_aside_leaves_the_answer_said_from_its_time() -> None:
    assert (
        Scheduled(sentence="Sure.", ends_at=6.0)
        in state_after(
            *A_CLIP_PLAYS,
            PlaybackPaused(at=1.0),
            VoiceDetected(at=3.0),
            plain_words("Louder.", at=5.0),
            SilenceLasted(ticket=0, at=5.0),
            Asked(sentences=("Sure.",), ending=False),
            *heard_whole(1, 1.0, 5.0),
        ).playing
    )


ANSWERED_OVER_THE_CLIP = (
    *WORDS_OVER_THE_CLIP,
    Asked(sentences=("Sure.",), ending=False),
    *heard_whole(1, 1.0, 5.0),
    TurnOver(),
)


def test_a_clip_whose_wait_ends_too_early_is_awaited_again_under_a_new_ticket() -> None:
    assert last_commands(*A_CLIP_PLAYS, *ANSWERED_OVER_THE_CLIP, ClipBackDue(ticket=3, at=5.5)) == (
        AwaitClipBack(ticket=4, until=6.0),
    )


def test_a_clip_brought_back_still_arriving_goes_on_arriving_moved_by_its_wait() -> None:
    arriving = (Asked(sentences=(CLIP,), ending=False), piece(0, at=0.0, duration=5.0))
    back = state_after(*arriving, *ANSWERED_OVER_THE_CLIP, ClipBackDue(ticket=3, at=6.0))
    assert (back.synthesizing, back.aside) == (Synthesis(ticket=0, sentence=CLIP, ends_at=10.0), None)


def test_a_clip_brought_back_moves_with_the_pause_of_the_mix_until_it_resumes() -> None:
    stop = Transcribed(
        ordered=None, text="Stop.", at=16.0, noise=False, stops=True, answered=False, approving=False, confirming=False
    )
    assert StopPlaying(heard_at=16.0) in last_commands(
        *A_CLIP_PLAYS, *ANSWERED_OVER_THE_CLIP, ClipBackDue(ticket=3, at=6.0), PlaybackResumed(at=8.0), stop
    )


def test_a_clip_stopped_while_still_arriving_lets_the_next_sentence_be_made() -> None:
    assert last_commands(
        Asked(sentences=(CLIP, FIRST), ending=False), piece(0, at=0.0, duration=3.0), ClipStopAsked(at=1.0)
    ) == (CancelSynthesis(ticket=0), StopClip(), Synthesize(ticket=1, sentence=FIRST))


def test_the_sentence_arriving_after_a_stopped_clip_ends_without_waiting_for_the_clip() -> None:
    stopped = state_after(
        Asked(sentences=(CLIP, FIRST), ending=False),
        *heard_whole(0, 10.0, 0.0),
        piece(1, at=0.5, duration=1.0),
        ClipStopAsked(at=2.0),
    )
    assert stopped.synthesizing == Synthesis(ticket=1, sentence=FIRST, ends_at=3.0)


def test_a_clip_stopped_while_set_aside_leaves_what_followed_it_to_come_back_at_once() -> None:
    aside = state_after(
        Asked(sentences=(CLIP, FIRST), ending=False),
        *heard_whole(0, 10.0, 0.0),
        *heard_whole(1, 1.0, 0.5),
        VoiceDetected(at=1.0),
        ClipStopAsked(at=2.0),
    ).aside
    assert aside is not None
    assert aside.playing == (Scheduled(sentence=FIRST, ends_at=2.0),)


def test_a_clip_stopped_while_set_aside_leaves_the_sentence_arriving_after_it_alone() -> None:
    history = converse(
        Asked(sentences=(CLIP, FIRST), ending=False),
        *heard_whole(0, 10.0, 0.0),
        piece(1, at=0.5, duration=1.0),
        VoiceDetected(at=1.0),
    )
    stopped, commands = step(history[0], ClipStopAsked(at=2.0))
    assert stopped.aside is not None
    assert (stopped.aside.streaming, commands) == (Streaming(ticket=1, sentence=FIRST, ends_at=11.0), (StopClip(),))


def test_a_clip_stopped_while_set_aside_and_still_arriving_is_no_longer_awaited() -> None:
    aside = state_after(*ARRIVING, ClipStopAsked(at=2.0)).aside
    assert aside is not None
    assert aside.streaming is None


def test_stopping_a_clip_while_the_sentence_before_it_still_plays_stops_the_clip_only() -> None:
    stopped = state_after(
        Asked(sentences=(FIRST, CLIP, SECOND), ending=False),
        *heard_whole(0, 1.0, 0.0),
        *heard_whole(1, 10.0, 0.1),
        *heard_whole(2, 1.0, 0.2),
        ClipStopAsked(at=0.5),
    )
    assert stopped.playing == (Scheduled(sentence=FIRST, ends_at=1.0), Scheduled(sentence=SECOND, ends_at=1.5))


def test_a_clip_set_aside_after_another_one_takes_only_itself_aside() -> None:
    aside = state_after(
        Asked(sentences=(CLIP, SECOND_CLIP), ending=False),
        *heard_whole(0, 2.0, 0.0),
        *heard_whole(1, 10.0, 0.1),
        VoiceDetected(at=3.0),
    ).aside
    assert aside is not None
    assert aside.playing == (Scheduled(sentence=SECOND_CLIP, ends_at=12.0),)


def test_a_clip_set_aside_still_arriving_after_a_sentence_takes_nothing_played_aside() -> None:
    aside = state_after(
        Asked(sentences=(FIRST, CLIP), ending=False),
        *heard_whole(0, 1.0, 0.0),
        piece(1, at=0.1, duration=5.0),
        VoiceDetected(at=1.5),
    ).aside
    assert aside is not None
    assert aside.playing == ()


def test_the_bridge_s_interjection_moves_with_a_pause_of_the_mix() -> None:
    assert state_after(
        Asked(sentences=(CLIP,), ending=False),
        *heard_whole(0, 3.0, 0.0),
        Interjected(duration=1.0, uninterruptible_for=0.0, at=0.5),
        PlaybackPaused(at=1.0),
        PlaybackResumed(at=3.0),
        Asked(sentences=(FIRST,), ending=False),
        Voiced(ticket=1, pcm=SOUND, duration=1.0, at=3.5),
    ).synthesizing == Synthesis(ticket=1, sentence=FIRST, ends_at=7.0)


def test_the_speaker_talking_once_the_answer_over_a_paused_clip_has_ended_stops_nothing() -> None:
    assert (
        last_commands(
            *A_CLIP_PLAYS,
            PlaybackPaused(at=1.0),
            VoiceDetected(at=3.0),
            plain_words("Louder.", at=5.0),
            SilenceLasted(ticket=0, at=5.0),
            Asked(sentences=("Sure.",), ending=False),
            *heard_whole(1, 1.0, 5.0),
            VoiceDetected(at=8.0),
        )
        == ()
    )


def test_a_cut_by_a_program_leaves_nothing_waiting_to_be_said() -> None:
    assert unspoken(state_after(Asked(sentences=(FIRST, SECOND), ending=False), CutAsked(at=1.0))) == ()


def test_each_acknowledgement_asked_takes_the_next_ticket() -> None:
    commands = commands_of(
        plain_words("Where are we?", at=1.0),
        SilenceLasted(ticket=0, at=2.0),
        Asked(sentences=("Good.",), ending=False),
        *voice(ticket=0, pcm=SOUND, duration=1.0, at=3.0),
        plain_words("And the logs.", at=10.0),
        SilenceLasted(ticket=3, at=10.0),
    )
    assert [command.ticket for command in commands if isinstance(command, Acknowledge)] == [0, 1]


def phrase(*, lasting: float, insisted: float, at: float) -> Interjected:
    return Interjected(duration=lasting, uninterruptible_for=insisted, at=at)


def left_after(*events: Event) -> tuple[tuple[Uninterruptible, ...], float]:
    state = state_after(*events)
    return state.uninterruptible, state.interjected_until


SAYING = (Asked(sentences=(FIRST,), ending=False), *voice(ticket=0, pcm=SOUND, duration=5.0, at=0.0))


def test_a_phrase_is_uninterruptible_from_its_start_after_what_plays() -> None:
    assert left_after(*SAYING, phrase(lasting=4.0, insisted=3.0, at=1.0)) == (
        (Uninterruptible(lasting=3.0, until=8.0),),
        9.0,
    )


def test_a_phrase_is_uninterruptible_no_longer_than_it_lasts() -> None:
    assert left_after(phrase(lasting=2.0, insisted=3.0, at=1.0)) == ((Uninterruptible(lasting=2.0, until=3.0),), 3.0)


def test_a_voice_that_cuts_the_reply_before_a_phrase_leaves_the_phrase_at_once() -> None:
    assert left_after(*SAYING, phrase(lasting=4.0, insisted=3.0, at=1.0), VoiceDetected(at=2.0)) == (
        (Uninterruptible(lasting=3.0, until=5.0),),
        5.0,
    )


def test_words_that_cut_the_reply_before_a_phrase_leave_the_phrase_at_once() -> None:
    assert left_after(*SAYING, phrase(lasting=4.0, insisted=3.0, at=1.0), plain_words("No.", at=2.0)) == (
        (Uninterruptible(lasting=3.0, until=5.0),),
        5.0,
    )


def test_words_over_a_phrase_leave_the_rest_of_its_uninterruptible_part() -> None:
    assert left_after(phrase(lasting=4.0, insisted=3.0, at=1.0), plain_words("No.", at=2.0)) == (
        (Uninterruptible(lasting=2.0, until=4.0),),
        4.0,
    )


def test_words_past_the_uninterruptible_part_leave_nothing() -> None:
    assert left_after(phrase(lasting=4.0, insisted=2.0, at=1.0), plain_words("No.", at=3.0)) == ((), 3.0)


def test_phrases_one_after_the_other_keep_their_uninterruptible_parts() -> None:
    both = (phrase(lasting=4.0, insisted=3.0, at=0.0), phrase(lasting=4.0, insisted=3.0, at=0.0))
    assert left_after(*both, plain_words("No.", at=1.0)) == ((Uninterruptible(lasting=5.0, until=6.0),), 6.0)


def test_a_phrase_over_is_forgotten_by_the_next() -> None:
    first, second = phrase(lasting=4.0, insisted=3.0, at=0.0), phrase(lasting=1.0, insisted=1.0, at=3.0)
    assert state_after(first, second).uninterruptible == (Uninterruptible(lasting=1.0, until=5.0),)


def test_a_phrase_still_heard_is_remembered_by_the_next() -> None:
    first, second = phrase(lasting=4.0, insisted=3.0, at=0.0), phrase(lasting=1.0, insisted=0.0, at=2.0)
    assert state_after(first, second).uninterruptible == (Uninterruptible(lasting=3.0, until=3.0),)


def test_a_phrase_paused_stays_uninterruptible_as_long_once_it_resumes() -> None:
    assert left_after(phrase(lasting=4.0, insisted=3.0, at=1.0), PlaybackPaused(at=2.0), PlaybackResumed(at=5.0)) == (
        (Uninterruptible(lasting=3.0, until=7.0),),
        8.0,
    )


def test_words_over_a_paused_phrase_count_none_of_the_pause() -> None:
    assert left_after(
        phrase(lasting=4.0, insisted=3.0, at=1.0), PlaybackPaused(at=2.0), plain_words("No.", at=4.0)
    ) == ((Uninterruptible(lasting=2.0, until=4.0),), 4.0)


def test_a_phrase_paused_is_not_forgotten_by_the_next() -> None:
    first, second = phrase(lasting=4.0, insisted=3.0, at=0.0), phrase(lasting=1.0, insisted=0.0, at=3.5)
    assert state_after(first, PlaybackPaused(at=2.0), second).uninterruptible == (
        Uninterruptible(lasting=3.0, until=3.0),
    )


TEA = NotificationAsked(sentence=FIRST, kind="timer", expires_after=60.0, uninterruptible_for=0.0)


def test_a_notification_voiced_is_forgotten_once_it_expires() -> None:
    assert (
        state_after(
            VoiceDetected(at=0.0), TEA, NotificationVoiced(ticket=0, pcm=SOUND), NotificationExpired(ticket=0)
        ).notifications
        == ()
    )


def test_each_notification_expires_under_its_own_ticket() -> None:
    waits = [command for command in commands_of(TEA, TEA) if isinstance(command, AwaitExpiry)]
    assert [wait.ticket for wait in waits] == [0, 1]


RAN = RanOrder(text="VLC pause.", at=datetime(2026, 12, 11, 9, 30, tzinfo=UTC))
SILENT = new_conversation(
    voice_ready=True,
    unanswered=(),
    settings=TurnSettings(end_of_turn=AT_ONCE, hold_music_delay=0.0, unanswered_after=0.0, answered_most_words=5),
    ending=Ending(question=(), within=0.0),
)
IN_A_TURN = replace(
    SILENT,
    heard=("Wait.", "Where are we?"),
    settling=4,
    interrupted=True,
    hearing=True,
    utterances=2,
    untold=(RAN,),
    reply_heard=True,
    replied=True,
    paused=Paused(sentences=(FIRST,), acknowledgement=None),
    waiting=(SECOND,),
    awaiting_hold=5,
    awaiting_acknowledgement=1,
)


def test_a_pause_hands_over_what_was_heard_keeps_what_was_to_say_and_waits_for_nothing_else() -> None:
    assert step(IN_A_TURN, PauseAsked(spoken=False)) == (
        replace(SILENT, listening_paused=True, working=True, utterances=2, waiting=(FIRST, SECOND)),
        (
            Forward(text="Wait. Where are we?", interrupted=True, pieces=2, failure=None, ran=(RAN,)),
            PauseListening(),
        ),
    )


def test_a_pause_said_takes_its_own_words_off_those_still_to_come() -> None:
    assert step(IN_A_TURN, PauseAsked(spoken=True))[0].utterances == 1


def test_a_pause_runs_the_order_heard_and_tells_nothing() -> None:
    ordering = replace(SILENT, heard=("VLC next.",), ordering=True, settling=4, hearing=True, untold=(RAN,))
    assert step(ordering, PauseAsked(spoken=False)) == (
        replace(SILENT, listening_paused=True, untold=(RAN,)),
        (RunOrder(text="VLC next."), PauseListening()),
    )


def test_a_resume_a_program_asks_leaves_the_words_still_to_come() -> None:
    paused = replace(SILENT, listening_paused=True, utterances=2)
    assert step(paused, ResumeAsked(spoken=False, at=5.0)) == (replace(SILENT, utterances=2), (ResumeListening(),))


def test_a_resume_said_takes_its_own_words_off_those_still_to_come() -> None:
    paused = replace(SILENT, listening_paused=True, utterances=2)
    assert step(paused, ResumeAsked(spoken=True, at=5.0))[0].utterances == 1


def test_a_resume_said_while_nothing_is_paused_is_a_noise() -> None:
    hearing = replace(SILENT, hearing=True, utterances=1)
    assert step(hearing, ResumeAsked(spoken=True, at=5.0)) == (SILENT, ())


def test_a_resume_a_program_asks_while_nothing_is_paused_changes_nothing() -> None:
    hearing = replace(SILENT, hearing=True, utterances=1)
    assert step(hearing, ResumeAsked(spoken=False, at=5.0)) == (hearing, ())


CARRIED = replace(
    new_conversation(
        voice_ready=False,
        unanswered=(FIRST,),
        settings=TurnSettings(end_of_turn=AT_ONCE, hold_music_delay=3.0, unanswered_after=4.0, answered_most_words=5),
        ending=Ending(question=(), within=0.0),
    ),
    next_ticket=1,
    next_acknowledgement=2,
    next_silence=3,
    notifications=(Notification(ticket=0, sentence="Tea.", kind="timer", uninterruptible_for=0.0),),
    next_notification=4,
    interjected_until=5.0,
    uninterruptible=(Uninterruptible(lasting=1.0, until=5.0),),
    held_since=2.0,
    rebuilt=True,
    holding=True,
)


def test_a_conversation_that_ends_carries_over_only_what_outlives_the_call() -> None:
    going = replace(CARRIED, voice_ready=True, working=True, listening_paused=True, untold=(RAN,))
    assert step(going, ConversationEnded()) == (
        replace(CARRIED, holding=False, rebuilt=False, hung_up=True),
        (StopHoldMusic(), ResumeListening(), TakeRebuilt()),
    )


def test_a_conversation_that_ends_while_listening_resumes_nothing() -> None:
    speaking = replace(CARRIED, voice_ready=True, holding=False)
    ended = replace(CARRIED, holding=False, rebuilt=False, hung_up=True)
    assert step(speaking, ConversationEnded()) == (ended, (TakeRebuilt(),))


def asked_to_resume(text: str) -> Transcribed:
    return Transcribed(
        ordered=Ordering.RESUME,
        text=text,
        at=5.0,
        noise=False,
        stops=False,
        answered=False,
        approving=False,
        confirming=False,
    )


def test_once_the_order_to_resume_ran_the_line_is_no_longer_hung_up() -> None:
    assert state_after(ConversationEnded(), asked_to_resume("Let's resume.")).hung_up is False


def test_words_settled_during_a_switch_are_no_longer_being_heard() -> None:
    assert (
        state_after(
            TransportSwitchAsked(), plain_words("Where are we?", at=1.0), SilenceLasted(ticket=0, at=2.0)
        ).hearing
        is False
    )


def test_words_settled_during_a_switch_await_no_more_silence() -> None:
    assert (
        state_after(
            TransportSwitchAsked(), plain_words("Where are we?", at=1.0), SilenceLasted(ticket=0, at=2.0)
        ).settling
        is None
    )


def answered_words(text: str, *, at: float) -> Transcribed:
    return replace(plain_words(text, at=at), answered=True)


def test_an_acknowledgement_that_answers_the_words_alone_leaves_the_turn_unacknowledged() -> None:
    assert (
        state_after(
            answered_words("Thanks.", at=1.0),
            SilenceLasted(ticket=0, at=2.0),
            AcknowledgementReady(ticket=0, words="Thanks.", sentence="You're welcome.", pcm=SOUND),
        ).acknowledged
        is False
    )
