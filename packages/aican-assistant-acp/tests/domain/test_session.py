from dataclasses import replace
from datetime import UTC, datetime
from typing import Final

from aican_assistant.ports import (
    AgentMessageChunk,
    Prompt,
    ToolCall,
    ToolCallCompleted,
    ToolCallUpdate,
    TurnEnded,
    TurnStarted,
)
from aican_assistant_acp.domain.session import (
    QUIET,
    UNTITLED,
    Answered,
    Blocked,
    Child,
    ChildActed,
    ChildChanged,
    ChildSaid,
    Delegate,
    Heard,
    Noticed,
    Outcome,
    Prompted,
    Remind,
    Said,
    Session,
    Spoke,
    Told,
    prompt_meta,
    session_meta,
    step,
)

MORNING: Final = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
RUNNING: Final = replace(QUIET, running=1)
AT_WORK: Final = Child(session_id="c1", label="Explore", running=True, message="")
WITH_A_CHILD: Final = replace(QUIET, children=(AT_WORK,))
WITH_A_CHILD_DONE: Final = replace(
    QUIET, children=(Child(session_id="c1", label="Explore", running=False, message=""),)
)
ENDED: Final = TurnEnded(working=False, agents=None)
ANSWERED: Final = Answered(stopped=False)


def heard(session: Session, *events: Heard) -> tuple[Outcome, ...]:
    told: tuple[Outcome, ...] = ()
    for event in events:
        session, updates = step(session, event)
        told = (*told, *updates)
    return told


def said(text: str) -> AgentMessageChunk:
    return AgentMessageChunk(text=text, recording=None, closing=False)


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
    assert heard(QUIET, Prompted(), Said(text="Done."), ANSWERED) == (TurnStarted(), Remind())


def test_a_reminded_turn_that_says_nothing_again_ends_in_silence() -> None:
    assert heard(QUIET, Prompted(), Said(text="Done."), ANSWERED, Said(text="Done."), ANSWERED) == (
        TurnStarted(),
        Remind(),
        ENDED,
    )


def test_the_turn_after_a_reminded_one_may_be_reminded_again() -> None:
    reminded = (Prompted(), Said(text="Done."), ANSWERED, ANSWERED)
    assert heard(QUIET, *reminded, *reminded).count(Remind()) == 2


def test_a_turn_that_spoke_and_wrote_more_ends() -> None:
    assert heard(QUIET, Prompted(), spoke("Here."), Said(text="Details."), ANSWERED)[-1] == ENDED


def test_a_turn_without_text_ends_in_silence() -> None:
    assert heard(QUIET, Prompted(), Said(text="  "), ANSWERED) == (TurnStarted(), ENDED)


def test_a_stopped_turn_that_wrote_text_ends_without_a_reminder() -> None:
    assert heard(QUIET, Prompted(), Said(text="Stopping."), Answered(stopped=True)) == (TurnStarted(), ENDED)


def test_a_turn_answered_while_another_runs_does_not_end() -> None:
    assert heard(replace(QUIET, running=2), Said(text="Half."), ANSWERED) == ()


def test_what_was_said_in_a_turn_does_not_count_for_the_next() -> None:
    assert heard(QUIET, Prompted(), spoke("Hi."), ANSWERED, Prompted(), Said(text="Done."), ANSWERED)[-1] == Remind()


def test_an_answer_with_no_turn_running_ends_none_below_zero() -> None:
    assert step(QUIET, ANSWERED) == (QUIET, (ENDED,))


def test_text_written_outside_a_turn_is_neither_said_nor_remembered() -> None:
    assert step(QUIET, Said(text="News.")) == (QUIET, ())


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
    assert heard(WITH_A_CHILD, *events)[-1] == ToolCallCompleted(tool_call_id="c1", content="Three notes.", agents=None)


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
    assert heard(WITH_A_CHILD_DONE, *events)[-1] == ToolCallCompleted(tool_call_id="c1", content="Fresh.", agents=None)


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
        Remind(),
    )


def test_a_plain_prompt_carries_no_meta() -> None:
    assert prompt_meta(Prompt(text="hi", interrupted=False, failure=None)) == {}


def test_a_prompt_tells_its_interruption_and_its_failed_order() -> None:
    prompt = Prompt(text="hi", interrupted=True, failure="no player")
    assert prompt_meta(prompt) == {"interrupted": "true", "order_failed": "no player"}


def test_a_foreground_command_refused_in_a_turn_hands_the_agent_the_notice() -> None:
    assert heard(QUIET, Prompted(), Blocked()) == (TurnStarted(), Delegate())


def test_a_turn_hands_the_notice_once_however_many_commands_are_refused() -> None:
    assert heard(QUIET, Prompted(), Blocked(), Blocked()).count(Delegate()) == 1


def test_the_next_turn_may_hand_the_notice_again() -> None:
    blocked = (Prompted(), Blocked(), ANSWERED)
    assert heard(QUIET, *blocked, *blocked).count(Delegate()) == 2


def test_the_notice_sent_as_a_prompt_does_not_open_a_new_turn_that_hands_it_again() -> None:
    assert heard(QUIET, Prompted(), Blocked(), Prompted(), Blocked()).count(Delegate()) == 1


def test_no_settings_of_the_session_send_no_meta() -> None:
    assert session_meta({}) == {}


def test_the_settings_of_the_session_reach_claude_code_s_options() -> None:
    settings: dict[str, object] = {"autoCompactEnabled": True, "autoCompactWindow": 200000}
    assert session_meta(settings) == {"claudeCode": {"options": {"settings": settings}}}


def test_nested_settings_of_the_session_are_sent_as_they_are() -> None:
    settings: dict[str, object] = {"permissions": {"allow": ["Bash(ls)"]}, "env": {"A": "1"}}
    assert session_meta(settings) == {"claudeCode": {"options": {"settings": settings}}}
