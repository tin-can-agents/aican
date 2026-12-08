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
    Answered,
    Heard,
    Prompted,
    Said,
    Session,
    Told,
    ToolChanged,
    ToolStarted,
    prompt_meta,
    step,
)

MORNING: Final = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
RUNNING: Final = Session(running=1, said="")


def heard(session: Session, *events: Heard) -> tuple[Update, ...]:
    told: tuple[Update, ...] = ()
    for event in events:
        session, updates = step(session, event)
        told = (*told, *updates)
    return told


def said(text: str) -> AgentMessageChunk:
    return AgentMessageChunk(text=text, recording=None, closing=False)


def changed(*, title: str | None, status: str | None) -> ToolChanged:
    return ToolChanged(tool_call_id="t1", title=title, status=status, content="Done.", at=MORNING)


def test_a_prompt_starts_a_turn() -> None:
    assert step(QUIET, Prompted()) == (RUNNING, (TurnStarted(),))


def test_a_second_prompt_during_a_turn_starts_none() -> None:
    assert step(RUNNING, Prompted()) == (Session(running=2, said=""), ())


def test_the_chunks_of_a_turn_are_said_together_when_it_ends() -> None:
    assert heard(QUIET, Prompted(), Said(text="Hello "), Said(text="there."), Answered()) == (
        TurnStarted(),
        said("Hello there."),
        TurnEnded(working=False, agents=None),
    )


def test_a_turn_answered_while_another_runs_says_its_text_and_does_not_end() -> None:
    assert heard(Session(running=2, said=""), Said(text="Half."), Answered()) == (said("Half."),)


def test_a_turn_that_said_nothing_ends_in_silence() -> None:
    assert heard(QUIET, Prompted(), Said(text="  "), Answered()) == (
        TurnStarted(),
        TurnEnded(working=False, agents=None),
    )


def test_an_answer_with_no_turn_running_ends_none_below_zero() -> None:
    assert step(QUIET, Answered()) == (QUIET, (TurnEnded(working=False, agents=None),))


def test_a_chunk_outside_a_turn_is_said_at_once() -> None:
    assert step(QUIET, Said(text="News.")) == (QUIET, (said("News."),))


def test_the_text_gathered_is_said_before_a_tool_call() -> None:
    assert heard(RUNNING, Said(text="Let me look."), ToolStarted(tool_call_id="t1", title="Read")) == (
        said("Let me look."),
        ToolCall(tool_call_id="t1", title="Read"),
    )


def test_a_tool_call_that_changes_its_title_is_updated() -> None:
    assert heard(RUNNING, changed(title="Reading", status="in_progress")) == (
        ToolCallUpdate(tool_call_id="t1", title="Reading", at=MORNING),
    )


def test_a_tool_call_that_changes_without_a_title_tells_nothing() -> None:
    assert heard(RUNNING, changed(title=None, status="in_progress")) == ()


def test_a_completed_tool_call_is_told_with_its_content() -> None:
    assert heard(RUNNING, changed(title=None, status="completed")) == (
        ToolCallCompleted(tool_call_id="t1", content="Done.", agents=None),
    )


def test_a_failed_tool_call_is_completed() -> None:
    assert heard(RUNNING, changed(title="Read", status="failed")) == (
        ToolCallCompleted(tool_call_id="t1", content="Done.", agents=None),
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
