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
    Update,
)
from aican_assistant_acp.domain.session import (
    QUIET,
    UNTITLED,
    Acted,
    Answered,
    Child,
    ChildActed,
    ChildChanged,
    ChildSaid,
    Heard,
    Noticed,
    Prompted,
    Said,
    Session,
    Told,
    prompt_meta,
    step,
)

MORNING: Final = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
RUNNING: Final = Session(running=1, said="", children=())
AT_WORK: Final = Child(session_id="c1", label="Explore", running=True, message="")
WITH_A_CHILD: Final = Session(running=0, said="", children=(AT_WORK,))
WITH_A_CHILD_DONE: Final = Session(
    running=0, said="", children=(Child(session_id="c1", label="Explore", running=False, message=""),)
)


def heard(session: Session, *events: Heard) -> tuple[Update, ...]:
    told: tuple[Update, ...] = ()
    for event in events:
        session, updates = step(session, event)
        told = (*told, *updates)
    return told


def said(text: str) -> AgentMessageChunk:
    return AgentMessageChunk(text=text, recording=None, closing=False)


def child(*, label: str | None, state: str | None) -> ChildChanged:
    return ChildChanged(session_id="c1", label=label, state=state)


def test_a_prompt_starts_a_turn() -> None:
    assert step(QUIET, Prompted()) == (RUNNING, (TurnStarted(),))


def test_a_second_prompt_during_a_turn_starts_none() -> None:
    assert step(RUNNING, Prompted()) == (Session(running=2, said="", children=()), ())


def test_the_chunks_of_a_turn_are_said_together_when_it_ends() -> None:
    assert heard(QUIET, Prompted(), Said(text="Hello "), Said(text="there."), Answered()) == (
        TurnStarted(),
        said("Hello there."),
        TurnEnded(working=False, agents=None),
    )


def test_a_turn_answered_while_another_runs_says_its_text_and_does_not_end() -> None:
    assert heard(Session(running=2, said="", children=()), Said(text="Half."), Answered()) == (said("Half."),)


def test_a_turn_that_said_nothing_ends_in_silence() -> None:
    assert heard(QUIET, Prompted(), Said(text="  "), Answered()) == (
        TurnStarted(),
        TurnEnded(working=False, agents=None),
    )


def test_an_answer_with_no_turn_running_ends_none_below_zero() -> None:
    assert step(QUIET, Answered()) == (QUIET, (TurnEnded(working=False, agents=None),))


def test_a_chunk_outside_a_turn_is_said_at_once() -> None:
    assert step(QUIET, Said(text="News.")) == (QUIET, (said("News."),))


def test_the_text_gathered_is_said_at_a_tool_call_of_the_assistant_which_is_no_agent() -> None:
    assert heard(RUNNING, Said(text="Let me look."), Acted()) == (said("Let me look."),)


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
    talking = Session(
        running=0, said="", children=(Child(session_id="c1", label="Explore", running=True, message="Done."),)
    )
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


def test_a_notice_is_said_without_cutting_the_text_gathered() -> None:
    assert step(Session(running=1, said="Half", children=()), Noticed(text="New.")) == (
        Session(running=1, said="Half", children=()),
        (said("New."),),
    )


def test_what_the_bridge_tells_is_said_after_the_text_gathered() -> None:
    assert heard(RUNNING, Said(text="Let me run it."), Told(text="rm is refused.")) == (
        said("Let me run it."),
        said("rm is refused."),
    )


def test_a_plain_prompt_carries_no_meta() -> None:
    assert prompt_meta(Prompt(text="hi", interrupted=False, acknowledgement=None, failure=None)) == {}


def test_a_prompt_tells_its_interruption_its_failed_order_and_its_acknowledgement() -> None:
    prompt = Prompt(text="hi", interrupted=True, acknowledgement="Yes.", failure="no player")
    assert prompt_meta(prompt) == {"interrupted": "true", "order_failed": "no player", "acknowledgement": "Yes."}
