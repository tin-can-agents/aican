from dataclasses import replace
from datetime import UTC, datetime
from typing import Final

from aican_assistant.ports import (
    AgentMessageChunk,
    ToolCall,
    ToolCallCompleted,
    ToolCallUpdate,
    TurnEnded,
    TurnStarted,
    Unsaid,
)
from aican_assistant_acp.domain.session import (
    QUIET,
    UNTITLED,
    UNTITLED_COMMAND,
    Answered,
    Asked,
    Billed,
    Blocked,
    Call,
    Called,
    Child,
    ChildActed,
    ChildChanged,
    ChildSaid,
    Closed,
    Compacted,
    Compacting,
    Delegate,
    Deliver,
    Heard,
    Hold,
    Noticed,
    Outcome,
    Phase,
    Prompted,
    Refuse,
    Rejected,
    Remind,
    Said,
    Session,
    Spoke,
    Told,
    Unheard,
    UnsaidLimit,
    UsedTool,
    step,
)

MORNING: Final = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
RUNNING: Final = replace(QUIET, running=1)
AT_WORK: Final = Child(session_id="c1", label="Explore", running=True, message="")
WITH_A_CHILD: Final = replace(QUIET, children=(AT_WORK,))
WITH_A_CHILD_DONE: Final = replace(
    QUIET, children=(Child(session_id="c1", label="Explore", running=False, message=""),)
)
ENDED: Final = TurnEnded(working=False)
LIMIT: Final = UnsaidLimit(ratio=3, floor=120)
ANSWERED: Final = Answered(stopped=False, limit=LIMIT)
UNSAID: Final = Remind(unheard=Unheard.TEXT)
BILLED: Final = Billed(reports=False)
REPORTED: Final = Billed(reports=True)
UNREPORTED: Final = Remind(unheard=Unheard.RESULT)
ASKED: Final = Asked(words=("Note.", "Hello."))
BEFORE: Final = UsedTool(speaking=False)
SPEAKING: Final = UsedTool(speaking=True)
REFUSED: Final = Refuse(words=("Note.", "Hello."), told=True)
REJECTED: Final = Rejected(text="The agent could not answer.")
SHORT_REPLY: Final = "Here is the full list."
LONG_REPLY: Final = "Milk, eggs, flour, butter, sugar, salt, yeast, apples, pears, cheese, rice and coffee."
LONG_TEXT: Final = (
    Said(text="1. Milk, two litres\n2. Eggs, a dozen\n3. Flour, one kilo\n4. Butter, salted\n"),
    Said(text="5. Sugar, brown\n6. Salt, coarse\n7. Yeast, dry\n8. Apples, four\n9. Pears, ripe\n"),
    Said(text="10. Cheese, a hard one\n11. Rice, basmati\n12. Coffee, ground\n"),
)

WRITTEN_LIST: Final = tuple(each.text for each in LONG_TEXT)


def heard(session: Session, *events: Heard) -> tuple[Outcome, ...]:
    told: tuple[Outcome, ...] = ()
    for event in events:
        session, updates = step(session, event)
        told = (*told, *updates)
    return told


def after(session: Session, *events: Heard) -> Session:
    for event in events:
        session, _ = step(session, event)
    return session


def said(text: str) -> AgentMessageChunk:
    return AgentMessageChunk(text=text, recording=None, closing=False)


def unsaid(*written: str, spoken: str = "") -> Unsaid:
    return Unsaid(
        said=len(spoken),
        written=sum(len(each.strip()) for each in written),
        ratio=LIMIT.ratio,
        floor=LIMIT.floor,
        text="".join(written),
    )


def child(*, label: str | None, state: str | None) -> ChildChanged:
    return ChildChanged(session_id="c1", label=label, state=state)


def spoke(text: str) -> Spoke:
    return Spoke(chunk=said(text))


def test_a_prompt_starts_a_turn() -> None:
    assert step(QUIET, Prompted()) == (RUNNING, (TurnStarted(),))


def test_a_second_prompt_during_a_turn_starts_none() -> None:
    assert step(RUNNING, Prompted()) == (replace(QUIET, running=2), ())


def test_what_the_assistant_sends_to_be_said_is_said_at_once() -> None:
    assert heard(QUIET, Prompted(), spoke("Hello there."), ANSWERED) == (TurnStarted(), said("Hello there."), ENDED)


def test_the_text_the_assistant_writes_is_never_said() -> None:
    assert said("Hello.") not in heard(QUIET, Prompted(), Said(text="Hello."), spoke("Hi."), ANSWERED)


def test_a_turn_that_wrote_text_and_said_nothing_reminds_the_assistant_instead_of_ending() -> None:
    assert heard(QUIET, Prompted(), Said(text="Done."), ANSWERED) == (TurnStarted(), unsaid("Done."), UNSAID)


def test_a_reminded_turn_that_says_nothing_again_ends_in_silence() -> None:
    assert heard(QUIET, Prompted(), Said(text="Done."), ANSWERED, Said(text="Done."), ANSWERED) == (
        TurnStarted(),
        unsaid("Done."),
        UNSAID,
        ENDED,
    )


def test_the_turn_after_a_reminded_one_may_be_reminded_again() -> None:
    reminded = (Prompted(), Said(text="Done."), ANSWERED, ANSWERED)
    assert heard(QUIET, *reminded, *reminded).count(UNSAID) == 2


def test_a_turn_that_spoke_and_wrote_a_little_more_ends() -> None:
    assert heard(QUIET, Prompted(), spoke("Here."), Said(text="Details."), ANSWERED)[-1] == ENDED


def test_a_turn_that_says_a_short_sentence_and_writes_much_more_reminds_the_assistant() -> None:
    assert heard(QUIET, Prompted(), spoke(SHORT_REPLY), *LONG_TEXT, ANSWERED)[-1] == UNSAID


def test_a_turn_that_says_most_of_what_it_writes_ends() -> None:
    assert heard(QUIET, Prompted(), spoke(LONG_REPLY), Said(text="The list is above."), ANSWERED)[-1] == ENDED


def test_a_turn_that_says_a_short_sentence_beside_a_short_note_ends() -> None:
    note = Said(text="The notes are in /home/user/notes/shopping.md, beside last week's list.")
    assert heard(QUIET, Prompted(), spoke(SHORT_REPLY), note, ANSWERED)[-1] == ENDED


def written_beside_said(*, written: int, said: int) -> tuple[Outcome, ...]:
    return heard(QUIET, Prompted(), spoke("s" * said), Said(text="w" * written), ANSWERED)


def test_a_turn_that_writes_three_times_what_it_says_ends() -> None:
    assert written_beside_said(written=150, said=50)[-1] == ENDED


def test_a_turn_that_writes_more_than_three_times_what_it_says_reminds_the_assistant() -> None:
    assert written_beside_said(written=151, said=50)[-1] == UNSAID


def test_a_turn_that_says_a_little_and_writes_up_to_the_minimum_ends() -> None:
    assert written_beside_said(written=120, said=10)[-1] == ENDED


def test_a_turn_that_says_a_little_and_writes_beyond_the_minimum_reminds_the_assistant() -> None:
    assert written_beside_said(written=121, said=10)[-1] == UNSAID


def answered_beside_said(limit: UnsaidLimit, *, written: int, said: int) -> tuple[Outcome, ...]:
    answered = Answered(stopped=False, limit=limit)
    return heard(QUIET, Prompted(), spoke("s" * said), Said(text="w" * written), answered)


def test_a_turn_that_writes_beyond_a_lower_ratio_reminds_the_assistant() -> None:
    assert answered_beside_said(UnsaidLimit(ratio=1, floor=0), written=60, said=50)[-1] == UNSAID


def test_a_turn_that_writes_up_to_a_higher_floor_ends() -> None:
    assert answered_beside_said(UnsaidLimit(ratio=3, floor=200), written=180, said=10)[-1] == ENDED


def test_a_reminder_tells_the_ratio_and_floor_of_its_answer() -> None:
    limit = UnsaidLimit(ratio=1, floor=0)
    told = answered_beside_said(limit, written=60, said=50)[-2]
    assert told == Unsaid(said=50, written=60, ratio=1, floor=0, text="w" * 60)


def test_a_reminder_tells_what_was_said_and_written_and_the_threshold_crossed() -> None:
    assert heard(QUIET, Prompted(), spoke(SHORT_REPLY), *LONG_TEXT, ANSWERED)[-2] == unsaid(
        *WRITTEN_LIST, spoken=SHORT_REPLY
    )


def test_a_reminder_of_an_unreported_result_tells_nothing_unsaid() -> None:
    assert heard(RUNNING, REPORTED, Said(text="Done."), ANSWERED) == (UNREPORTED,)


def test_the_text_written_before_a_turn_is_not_told_in_its_reminder() -> None:
    assert heard(QUIET, Said(text="Earlier."), Prompted(), Said(text="Done."), ANSWERED)[-2] == unsaid("Done.")


def test_a_turn_that_says_a_short_sentence_beside_much_text_is_reminded_once() -> None:
    once = (spoke(SHORT_REPLY), *LONG_TEXT, ANSWERED)
    assert heard(QUIET, Prompted(), *once, *once) == (
        TurnStarted(),
        said(SHORT_REPLY),
        unsaid(*WRITTEN_LIST, spoken=SHORT_REPLY),
        UNSAID,
        said(SHORT_REPLY),
        ENDED,
    )


def test_a_turn_without_text_ends_in_silence() -> None:
    assert heard(QUIET, Prompted(), Said(text="  "), ANSWERED) == (TurnStarted(), ENDED)


def test_a_stopped_turn_that_wrote_text_ends_without_a_reminder() -> None:
    assert heard(QUIET, Prompted(), Said(text="Stopping."), Answered(stopped=True, limit=LIMIT)) == (
        TurnStarted(),
        ENDED,
    )


def test_a_prompt_the_agent_rejects_is_said_to_have_failed_and_ends_the_turn() -> None:
    assert heard(QUIET, Prompted(), REJECTED) == (TurnStarted(), said("The agent could not answer."), ENDED)


def test_a_rejected_prompt_after_text_written_reminds_of_nothing() -> None:
    assert heard(QUIET, Prompted(), Said(text="Done."), REJECTED)[-1] == ENDED


def test_a_rejected_prompt_after_a_background_work_reported_reminds_of_nothing() -> None:
    assert heard(RUNNING, REPORTED, REJECTED)[-1] == ENDED


def test_a_prompt_rejected_while_another_runs_is_said_without_ending_the_turn() -> None:
    assert heard(replace(QUIET, running=2), REJECTED) == (said("The agent could not answer."),)


def test_a_rejected_prompt_leaves_nothing_of_its_turn_behind() -> None:
    assert after(RUNNING, REPORTED, Said(text="Done."), REJECTED) == QUIET


def test_a_turn_answered_while_another_runs_does_not_end() -> None:
    assert heard(replace(QUIET, running=2), Said(text="Half."), ANSWERED) == ()


def test_what_was_said_in_a_turn_does_not_count_for_the_next() -> None:
    assert heard(QUIET, Prompted(), spoke("Hi."), ANSWERED, Prompted(), Said(text="Done."), ANSWERED)[-1] == Remind(
        unheard=Unheard.TEXT
    )


def test_an_answer_with_no_turn_running_ends_none_below_zero() -> None:
    assert step(QUIET, ANSWERED) == (QUIET, (ENDED,))


def test_text_written_outside_a_turn_is_neither_said_nor_remembered() -> None:
    assert step(QUIET, Said(text="News.")) == (QUIET, ())


def test_a_background_work_reported_without_a_word_reminds_the_assistant() -> None:
    assert heard(QUIET, REPORTED) == (TurnStarted(), UNREPORTED)


def test_a_prompt_answered_while_a_background_work_is_reminded_of_does_not_end_the_turn() -> None:
    assert heard(QUIET, REPORTED, Prompted(), ANSWERED) == (TurnStarted(), UNREPORTED)


def test_what_was_said_outside_a_turn_does_not_count_for_the_next() -> None:
    assert heard(QUIET, spoke("News."), Prompted(), Said(text="Done."), ANSWERED)[-1] == UNSAID


def test_a_background_work_reported_aloud_reminds_of_nothing() -> None:
    assert heard(QUIET, spoke("The tests pass."), REPORTED) == (said("The tests pass."),)


def test_what_was_said_before_a_work_was_billed_reports_no_other() -> None:
    assert heard(QUIET, spoke("The tests pass."), REPORTED, REPORTED)[-1] == UNREPORTED


def test_a_work_billed_that_reports_no_background_work_reminds_of_nothing() -> None:
    assert heard(QUIET, BILLED) == ()


def test_a_background_work_reminded_of_lets_its_turn_end_without_a_word() -> None:
    assert heard(QUIET, REPORTED, Said(text="Only a step."), ANSWERED)[-1] == ENDED


def test_the_reminder_of_a_background_work_leaves_nothing_behind() -> None:
    assert after(QUIET, spoke("News."), BILLED, REPORTED, ANSWERED) == QUIET


def test_a_background_work_reported_while_the_assistant_is_reminded_reminds_it_no_more() -> None:
    assert heard(QUIET, REPORTED, REPORTED, ANSWERED) == (TurnStarted(), UNREPORTED, ENDED)


def test_a_background_work_reported_during_a_turn_waits_for_its_end_to_remind() -> None:
    assert heard(RUNNING, REPORTED) == ()


def test_a_background_work_reported_during_a_turn_that_speaks_of_something_else_is_reminded_at_its_end() -> None:
    assert heard(RUNNING, REPORTED, spoke("Something else."), ANSWERED)[-1] == UNREPORTED


def test_a_reminder_of_a_background_work_replaces_the_one_of_a_text() -> None:
    assert heard(RUNNING, REPORTED, Said(text="Done."), ANSWERED) == (UNREPORTED,)


def test_a_background_work_of_a_stopped_turn_reminds_of_nothing() -> None:
    assert heard(RUNNING, REPORTED, Answered(stopped=True, limit=LIMIT)) == (ENDED,)


def test_a_background_work_of_a_stopped_turn_is_not_reminded_at_the_end_of_the_next() -> None:
    assert heard(RUNNING, REPORTED, Answered(stopped=True, limit=LIMIT), Prompted(), ANSWERED)[-1] == ENDED


def test_a_background_command_reported_without_a_word_finishes_its_agent_then_reminds() -> None:
    assert heard(QUIET, *launched(), EXITED, REPORTED) == (STARTED, finished(), TurnStarted(), UNREPORTED)


def test_a_child_session_announced_at_work_starts_an_agent() -> None:
    assert step(QUIET, child(label="Explore", state="running")) == (
        WITH_A_CHILD,
        (ToolCall(tool_call_id="c1", title="Explore"),),
    )


def test_a_child_session_announced_without_a_label_is_an_untitled_agent() -> None:
    assert heard(QUIET, child(label=None, state=None)) == (ToolCall(tool_call_id="c1", title=UNTITLED),)


def test_a_child_session_first_seen_idle_starts_no_agent() -> None:
    assert heard(QUIET, child(label="Explore", state="idle")) == ()


def test_the_latest_action_of_a_child_session_is_told() -> None:
    assert heard(WITH_A_CHILD, ChildActed(session_id="c1", title="Read notes.md", at=MORNING)) == (
        ToolCallUpdate(tool_call_id="c1", title="Read notes.md", at=MORNING),
    )


def test_an_idle_child_session_completes_its_agent_with_its_last_message() -> None:
    events = (
        ChildSaid(session_id="c1", text="Looking. "),
        ChildActed(session_id="c1", title="Read", at=MORNING),
        ChildSaid(session_id="c1", text="Three notes. "),
        child(label=None, state="idle"),
    )
    assert heard(WITH_A_CHILD, *events)[-1] == ToolCallCompleted(tool_call_id="c1", content="Three notes.")


def test_a_completed_agent_is_kept_at_rest_with_nothing_left_to_tell() -> None:
    talking = replace(QUIET, children=(Child(session_id="c1", label="Explore", running=True, message="Done."),))
    assert step(talking, child(label=None, state="idle"))[0] == WITH_A_CHILD_DONE


def test_what_a_child_session_says_at_rest_is_left_out_of_its_next_completion() -> None:
    events = (
        ChildSaid(session_id="c1", text="Late. "),
        child(label=None, state="running"),
        ChildSaid(session_id="c1", text="Fresh."),
        child(label=None, state="idle"),
    )
    assert heard(WITH_A_CHILD_DONE, *events)[-1] == ToolCallCompleted(tool_call_id="c1", content="Fresh.")


def test_what_a_child_session_says_is_never_said_aloud() -> None:
    assert heard(WITH_A_CHILD, ChildSaid(session_id="c1", text="Three notes.")) == ()


def test_a_child_session_at_work_again_starts_its_agent_again_under_its_new_label() -> None:
    assert heard(WITH_A_CHILD_DONE, child(label="Explore again", state="running")) == (
        ToolCall(tool_call_id="c1", title="Explore again"),
    )


def test_a_child_session_still_at_work_starts_nothing() -> None:
    assert heard(WITH_A_CHILD, child(label="Explore", state="requires_action")) == ()


def test_a_child_session_idle_again_completes_nothing() -> None:
    assert heard(WITH_A_CHILD_DONE, child(label=None, state="idle")) == ()


def test_an_unknown_child_session_neither_says_nor_acts() -> None:
    assert (
        heard(QUIET, ChildSaid(session_id="c9", text="Hi."), ChildActed(session_id="c9", title="Read", at=MORNING))
        == ()
    )


def test_a_child_session_at_rest_tells_no_action() -> None:
    assert heard(WITH_A_CHILD_DONE, ChildActed(session_id="c1", title="Read", at=MORNING)) == ()


def test_a_notice_of_the_bridge_is_said() -> None:
    assert step(RUNNING, Noticed(text="New.")) == (RUNNING, (said("New."),))


def test_what_the_bridge_tells_is_said_and_does_not_count_as_the_assistant_speaking() -> None:
    assert heard(RUNNING, Said(text="Let me run it."), Told(text="rm is refused."), ANSWERED) == (
        said("rm is refused."),
        unsaid("Let me run it."),
        UNSAID,
    )


def test_a_foreground_command_refused_in_a_turn_hands_the_agent_the_notice() -> None:
    assert heard(QUIET, Prompted(), Blocked()) == (TurnStarted(), Delegate())


def test_a_turn_hands_the_notice_once_however_many_commands_are_refused() -> None:
    assert heard(QUIET, Prompted(), Blocked(), Blocked()).count(Delegate()) == 1


def test_the_next_turn_may_hand_the_notice_again() -> None:
    blocked = (Prompted(), Blocked(), ANSWERED)
    assert heard(QUIET, *blocked, *blocked).count(Delegate()) == 2


def test_the_notice_sent_as_a_prompt_does_not_open_a_new_turn_that_hands_it_again() -> None:
    assert heard(QUIET, Prompted(), Blocked(), Prompted(), Blocked()).count(Delegate()) == 1


def called(*, status: str | None, exited: bool) -> Called:
    return Called(
        tool_call_id="b1",
        title="Runs a command",
        tool="Bash",
        background=True,
        status=status,
        exited=exited,
    )


def launched(tool_call_id: str = "b1") -> tuple[Heard, ...]:
    return (
        replace(called(status="pending", exited=False), tool_call_id=tool_call_id),
        replace(called(status="completed", exited=False), tool_call_id=tool_call_id),
    )


def finished(tool_call_id: str = "b1") -> ToolCallCompleted:
    return ToolCallCompleted(tool_call_id=tool_call_id, content="")


EXITED: Final = Called(tool_call_id="b1", title=None, tool=None, background=False, status=None, exited=True)
STARTED: Final = ToolCall(tool_call_id="b1", title="Runs a command")


def test_a_command_left_running_in_the_background_starts_an_agent() -> None:
    assert heard(QUIET, *launched()) == (STARTED,)


def test_a_command_told_to_run_in_the_background_by_a_later_update_starts_an_agent() -> None:
    events = (
        replace(called(status="pending", exited=False), background=False),
        called(status=None, exited=False),
        replace(called(status="completed", exited=False), background=False),
    )
    assert heard(QUIET, *events) == (STARTED,)


def test_a_command_first_seen_without_a_title_is_an_untitled_command() -> None:
    event = replace(EXITED, title=None, tool="Bash", background=True, status="completed", exited=False)
    assert heard(QUIET, event) == (ToolCall(tool_call_id="b1", title=UNTITLED_COMMAND),)


def test_a_background_command_already_ended_at_its_launch_starts_no_agent() -> None:
    assert heard(QUIET, called(status="pending", exited=False), called(status="completed", exited=True)) == ()


def test_a_refused_background_command_starts_no_agent() -> None:
    assert heard(QUIET, called(status="pending", exited=False), called(status="failed", exited=False)) == ()


def test_a_refused_call_is_forgotten() -> None:
    assert after(QUIET, called(status="pending", exited=False), called(status="failed", exited=False)) == QUIET


def test_a_call_first_seen_by_its_exit_is_kept_as_an_untitled_call_in_the_foreground() -> None:
    unknown = Call(
        tool_call_id="b1",
        title=UNTITLED_COMMAND,
        tool=None,
        background=False,
        phase=Phase.CALLED,
    )
    assert after(QUIET, EXITED) == replace(QUIET, calls=(unknown,))


def test_a_later_change_of_a_background_command_still_running_does_not_end_it() -> None:
    assert heard(QUIET, *launched(), called(status="completed", exited=False), BILLED) == (STARTED,)


def test_a_command_in_the_foreground_starts_no_agent() -> None:
    assert heard(QUIET, replace(called(status="completed", exited=False), background=False)) == ()


def test_another_tool_left_in_the_background_starts_no_agent() -> None:
    assert heard(QUIET, replace(called(status="completed", exited=False), tool="Agent")) == ()


def test_a_call_still_running_starts_no_agent() -> None:
    assert heard(QUIET, called(status="in_progress", exited=False)) == ()


def test_a_background_command_that_ends_stays_at_work_until_a_turn_is_billed() -> None:
    assert heard(QUIET, *launched(), EXITED) == (STARTED,)


def test_the_first_turn_billed_once_a_background_command_ended_finishes_its_agent() -> None:
    assert heard(QUIET, *launched(), EXITED, BILLED) == (STARTED, finished())


def test_a_turn_billed_while_a_background_command_runs_finishes_nothing() -> None:
    assert heard(QUIET, *launched(), BILLED) == (STARTED,)


def test_a_background_command_ended_after_a_billed_turn_is_finished_by_the_next() -> None:
    assert heard(QUIET, *launched(), BILLED, EXITED, BILLED) == (STARTED, finished())


def test_a_finished_command_is_forgotten() -> None:
    assert after(QUIET, *launched(), EXITED, BILLED) == QUIET


def test_a_call_that_completed_is_forgotten() -> None:
    assert heard(QUIET, called(status="completed", exited=True), EXITED, BILLED) == ()


def test_a_billed_turn_forgets_the_calls_it_left_unfinished() -> None:
    assert after(QUIET, called(status="pending", exited=False), BILLED) == QUIET


def test_an_exit_of_a_call_never_seen_finishes_nothing() -> None:
    assert heard(QUIET, EXITED, BILLED) == ()


def test_two_background_commands_are_two_agents() -> None:
    assert heard(QUIET, *launched("b1"), *launched("b2")) == (STARTED, replace(STARTED, tool_call_id="b2"))


def test_a_closed_session_finishes_every_background_command_still_counted() -> None:
    assert heard(QUIET, *launched("b1"), *launched("b2"), EXITED, Closed()) == (
        STARTED,
        replace(STARTED, tool_call_id="b2"),
        finished("b2"),
        finished("b1"),
    )


def test_a_closed_session_forgets_every_call() -> None:
    assert (
        after(QUIET, *launched("b1"), replace(called(status="pending", exited=False), tool_call_id="b2"), Closed())
        == QUIET
    )


def test_the_words_of_the_user_start_a_turn_whose_tools_are_refused_until_the_assistant_speaks() -> None:
    assert step(QUIET, ASKED) == (replace(RUNNING, unannounced=True, words=("Note.", "Hello.")), (TurnStarted(),))


def test_a_tool_used_before_speaking_cancels_the_turn_and_tells_the_words_again() -> None:
    assert heard(QUIET, ASKED, BEFORE) == (TurnStarted(), REFUSED)


def test_the_turn_cancelled_before_speaking_lasts_until_the_assistant_answers_its_refusal() -> None:
    assert heard(QUIET, ASKED, BEFORE, ANSWERED) == (TurnStarted(), REFUSED)


def test_the_refusal_told_ends_the_turn_once_answered() -> None:
    assert heard(QUIET, ASKED, BEFORE, ANSWERED, ANSWERED)[-1] == ENDED


def test_the_tools_used_while_the_turn_is_being_cancelled_are_refused_with_it() -> None:
    assert heard(QUIET, ASKED, BEFORE, BEFORE) == (TurnStarted(), REFUSED)


def test_a_tool_used_before_speaking_again_after_the_refusal_cancels_without_telling_it_again() -> None:
    assert heard(QUIET, ASKED, BEFORE, ANSWERED, BEFORE) == (TurnStarted(), REFUSED, Refuse(words=(), told=False))


def test_a_tool_that_speaks_lifts_the_refusal() -> None:
    assert heard(QUIET, ASKED, SPEAKING, BEFORE) == (TurnStarted(),)


def test_what_the_assistant_says_lifts_the_refusal() -> None:
    assert heard(QUIET, ASKED, spoke("Let me look."), BEFORE) == (TurnStarted(), said("Let me look."))


def test_a_tool_that_speaks_while_the_turn_is_being_cancelled_lifts_the_refusal() -> None:
    assert not after(QUIET, ASKED, BEFORE, SPEAKING).unannounced


def test_a_turn_the_bridge_starts_refuses_no_tool() -> None:
    assert heard(QUIET, Prompted(), BEFORE) == (TurnStarted(),)


def test_a_turn_a_background_work_starts_refuses_no_tool() -> None:
    assert heard(QUIET, REPORTED, BEFORE) == (TurnStarted(), UNREPORTED)


def test_words_that_join_a_turn_already_running_refuse_no_tool() -> None:
    assert heard(RUNNING, ASKED, BEFORE) == ()


def test_words_that_join_a_turn_whose_tools_are_refused_are_told_again_with_the_first() -> None:
    assert heard(QUIET, ASKED, Asked(words=("More.",)), BEFORE)[-1] == Refuse(
        words=("Note.", "Hello.", "More."), told=True
    )


def test_a_turn_that_ends_before_the_assistant_speaks_leaves_no_refusal_behind() -> None:
    assert after(QUIET, ASKED, ANSWERED) == QUIET


def test_a_turn_reminded_before_the_assistant_speaks_still_refuses_its_tools() -> None:
    assert heard(QUIET, ASKED, Said(text="Done."), ANSWERED, BEFORE) == (
        TurnStarted(),
        unsaid("Done."),
        UNSAID,
        REFUSED,
    )


UNANNOUNCED: Final = replace(RUNNING, unannounced=True, words=("Note.", "Hello."))
TOLD_AGAIN: Final = (ASKED, BEFORE, ANSWERED, BEFORE)


def test_the_cancelled_prompt_answered_leaves_the_refusal_told_and_the_turn_running() -> None:
    assert after(QUIET, ASKED, BEFORE, ANSWERED) == replace(UNANNOUNCED, refused=True)


def test_the_cancelled_prompt_rejected_leaves_the_refusal_told_and_the_turn_running() -> None:
    assert after(QUIET, ASKED, BEFORE, REJECTED) == replace(UNANNOUNCED, refused=True)


def test_a_turn_cancelled_twice_before_speaking_is_reminded_of_its_text_with_its_tools_still_refused() -> None:
    assert after(QUIET, *TOLD_AGAIN, Said(text="Done."), ANSWERED) == replace(
        UNANNOUNCED, refused=True, written=len("Done."), writing="Done.", reminding=True
    )


def test_a_turn_cancelled_twice_before_speaking_leaves_nothing_behind() -> None:
    assert after(QUIET, *TOLD_AGAIN, ANSWERED) == QUIET


def test_what_the_assistant_says_lifts_the_refusal_and_keeps_the_words() -> None:
    assert after(QUIET, ASKED, spoke("Let me look.")) == replace(
        UNANNOUNCED, unannounced=False, said=len("Let me look."), aloud=True
    )


def test_a_tool_that_speaks_lifts_the_refusal_and_keeps_the_rest() -> None:
    assert after(QUIET, ASKED, SPEAKING) == replace(UNANNOUNCED, unannounced=False)


def test_words_that_join_a_turn_already_running_only_count_one_more_prompt() -> None:
    assert after(RUNNING, ASKED) == replace(QUIET, running=2)


COMPACTING: Final = Compacting(text="One moment.")
COMPACTED: Final = Compacted(text="I am back.", stopped=False)
STOPPED: Final = Compacted(text="I am back.", stopped=True)
HELD: Final = Deliver(words=("Note.", "Hello."))


def test_a_compaction_outside_a_turn_starts_one_and_is_said() -> None:
    assert heard(QUIET, COMPACTING) == (TurnStarted(), said("One moment."))


def test_a_compaction_during_a_turn_is_only_said() -> None:
    assert heard(RUNNING, COMPACTING) == (said("One moment."),)


def test_a_compaction_told_twice_is_said_once() -> None:
    assert heard(QUIET, COMPACTING, COMPACTING) == (TurnStarted(), said("One moment."))


def test_a_compaction_outside_a_turn_ends_its_turn_once_over() -> None:
    assert heard(QUIET, COMPACTING, COMPACTED)[-1] == ENDED


def test_a_compaction_outside_a_turn_leaves_nothing_behind() -> None:
    assert after(QUIET, COMPACTING, COMPACTED) == QUIET


def test_a_compaction_during_a_turn_leaves_the_turn_running_once_over() -> None:
    assert after(RUNNING, COMPACTING, COMPACTED) == RUNNING


def test_the_end_of_a_compaction_is_said() -> None:
    assert heard(RUNNING, COMPACTING, COMPACTED) == (said("One moment."), said("I am back."))


def test_the_end_of_a_compaction_is_said_before_the_words_held_are_delivered() -> None:
    assert heard(QUIET, COMPACTING, ASKED, COMPACTED)[-2:] == (said("I am back."), HELD)


def test_the_end_of_a_stopped_compaction_says_nothing() -> None:
    assert heard(RUNNING, COMPACTING, STOPPED) == (said("One moment."),)


def test_the_end_of_a_compaction_never_started_is_ignored() -> None:
    assert heard(QUIET, COMPACTED) == ()


def test_the_words_said_during_a_compaction_are_held() -> None:
    assert heard(QUIET, COMPACTING, ASKED) == (TurnStarted(), said("One moment."), Hold())


def test_the_words_held_are_delivered_once_the_compaction_is_over() -> None:
    assert heard(QUIET, COMPACTING, ASKED, COMPACTED)[-1] == HELD


def test_the_words_held_twice_are_delivered_together() -> None:
    assert heard(QUIET, COMPACTING, ASKED, Asked(words=("More.",)), COMPACTED)[-1] == Deliver(
        words=("Note.", "Hello.", "More.")
    )


def test_the_words_delivered_start_a_turn_whose_tools_are_refused_until_the_assistant_speaks() -> None:
    assert after(QUIET, COMPACTING, ASKED, COMPACTED) == UNANNOUNCED


def test_the_words_delivered_during_a_turn_join_it() -> None:
    assert after(RUNNING, COMPACTING, ASKED, COMPACTED) == replace(QUIET, running=2)


def test_the_words_held_are_dropped_when_the_compaction_is_stopped() -> None:
    assert heard(QUIET, COMPACTING, ASKED, STOPPED)[-1] == ENDED


def test_a_stopped_compaction_during_a_turn_leaves_the_turn_running() -> None:
    assert after(RUNNING, COMPACTING, ASKED, STOPPED) == RUNNING


def test_a_turn_answered_during_a_compaction_waits_for_its_end() -> None:
    assert heard(RUNNING, COMPACTING, ANSWERED) == (said("One moment."),)


def test_a_turn_answered_during_a_compaction_ends_with_it() -> None:
    assert heard(RUNNING, COMPACTING, ANSWERED, COMPACTED)[-1] == ENDED


def test_a_turn_rejected_during_a_compaction_waits_for_its_end() -> None:
    assert heard(RUNNING, COMPACTING, REJECTED) == (said("One moment."), said("The agent could not answer."))


def test_the_sentence_of_a_compaction_is_not_the_assistant_speaking() -> None:
    assert heard(QUIET, Prompted(), COMPACTING, COMPACTED, Said(text="Done."), ANSWERED)[-1] == UNSAID
