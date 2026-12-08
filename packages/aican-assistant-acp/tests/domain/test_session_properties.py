from datetime import UTC, datetime
from typing import Final

from aican_assistant.ports import AgentMessageChunk, ToolCall, ToolCallCompleted, TurnEnded, TurnStarted, Update
from aican_assistant_acp.domain.session import (
    QUIET,
    Answered,
    ChildChanged,
    ChildSaid,
    Heard,
    Prompted,
    Said,
    Session,
    step,
)
from hypothesis import given
from hypothesis import strategies as st

MORNING: Final = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
WORDS: Final = st.text(alphabet="abc .", min_size=1)


def played(events: list[Heard]) -> tuple[Session, tuple[Update, ...]]:
    session, told = QUIET, ()
    for event in events:
        session, updates = step(session, event)
        told = (*told, *updates)
    return session, told


def turn(chunks: list[str]) -> list[Heard]:
    return [Prompted(), *(Said(text=chunk) for chunk in chunks), Answered()]


def count(told: tuple[Update, ...], kind: type) -> int:
    return sum(isinstance(update, kind) for update in told)


@given(turns=st.lists(st.lists(WORDS)))
def test_every_turn_started_ends(turns: list[list[str]]) -> None:
    _, told = played([event for chunks in turns for event in turn(chunks)])
    assert count(told, TurnStarted) == count(told, TurnEnded) == len(turns)


@given(chunks=st.lists(WORDS))
def test_a_turn_says_its_chunks_together_once(chunks: list[str]) -> None:
    session, told = played(turn(chunks))
    spoken = [update.text for update in told if isinstance(update, AgentMessageChunk)]
    expected = "".join(chunks).strip()
    assert (session, spoken) == (QUIET, [expected] if expected else [])


STATES: Final = st.sampled_from([None, "running", "requires_action", "idle"])


def children_told(states: list[str | None]) -> tuple[Update, ...]:
    _, told = played([ChildChanged(session_id="c1", label="Explore", state=state) for state in states])
    return told


@given(states=st.lists(STATES))
def test_an_agent_is_never_completed_more_often_than_it_started(states: list[str | None]) -> None:
    told = children_told(states)
    assert 0 <= count(told, ToolCall) - count(told, ToolCallCompleted) <= 1


@given(texts=st.lists(WORDS))
def test_nothing_a_child_session_says_is_said_aloud(texts: list[str]) -> None:
    announced = [ChildChanged(session_id="c1", label="Explore", state="running")]
    _, told = played([*announced, *(ChildSaid(session_id="c1", text=text) for text in texts)])
    assert count(told, AgentMessageChunk) == 0
