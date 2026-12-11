from datetime import UTC, datetime
from typing import Final

from aican_assistant.ports import AgentMessageChunk, ToolCall, ToolCallCompleted, TurnEnded, TurnStarted
from aican_assistant_acp.domain.session import (
    QUIET,
    Answered,
    ChildChanged,
    ChildSaid,
    Heard,
    Outcome,
    Prompted,
    Remind,
    Said,
    Session,
    Spoke,
    session_meta,
    step,
)
from hypothesis import given
from hypothesis import strategies as st

MORNING: Final = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
WORDS: Final = st.text(alphabet="abc .", min_size=1)
ANSWERED: Final = Answered(stopped=False)


def played_from(session: Session, events: list[Heard]) -> tuple[Session, tuple[Outcome, ...]]:
    told: tuple[Outcome, ...] = ()
    for event in events:
        session, updates = step(session, event)
        told = (*told, *updates)
    return session, told


def played(events: list[Heard]) -> tuple[Session, tuple[Outcome, ...]]:
    return played_from(QUIET, events)


def spoken(text: str) -> Spoke:
    return Spoke(chunk=AgentMessageChunk(text=text, recording=None, closing=False))


def turn(chunks: list[str], replies: list[str]) -> list[Heard]:
    return [Prompted(), *(Said(text=chunk) for chunk in chunks), *(spoken(text) for text in replies), ANSWERED]


def conversed(turns: list[tuple[list[str], list[str]]]) -> tuple[Session, tuple[Outcome, ...]]:
    session, told = QUIET, ()
    for chunks, replies in turns:
        session, updates = played_from(session, turn(chunks, replies))
        reminded = Remind() in updates
        session, again = played_from(session, turn(chunks, [])[1:] if reminded else [])
        told = (*told, *updates, *again)
    return session, told


def count(told: tuple[Outcome, ...], kind: type) -> int:
    return sum(isinstance(update, kind) for update in told)


def heard_aloud(told: tuple[Outcome, ...]) -> list[str]:
    return [update.text for update in told if isinstance(update, AgentMessageChunk)]


TURNS: Final = st.lists(st.tuples(st.lists(WORDS), st.lists(WORDS)))


@given(turns=TURNS)
def test_every_turn_started_ends_even_when_reminded_once(turns: list[tuple[list[str], list[str]]]) -> None:
    session, told = conversed(turns)
    assert (count(told, TurnStarted), count(told, TurnEnded), session) == (len(turns), len(turns), QUIET)


@given(turns=TURNS)
def test_a_turn_is_reminded_at_most_once(turns: list[tuple[list[str], list[str]]]) -> None:
    _, told = conversed(turns)
    assert count(told, Remind) <= len(turns)


@given(chunks=st.lists(WORDS), replies=st.lists(WORDS))
def test_only_what_is_sent_to_be_said_is_said(chunks: list[str], replies: list[str]) -> None:
    _, told = played(turn(chunks, replies))
    assert heard_aloud(told) == replies


STATES: Final = st.sampled_from([None, "running", "requires_action", "idle"])


def children_told(states: list[str | None]) -> tuple[Outcome, ...]:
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


JSON: Final = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(),
    lambda children: st.lists(children) | st.dictionaries(st.text(), children),
    max_leaves=10,
)


@given(settings=st.dictionaries(st.text(), JSON, min_size=1))
def test_the_settings_of_the_session_are_found_untouched_in_its_meta(settings: dict[str, object]) -> None:
    assert session_meta(settings)["claudeCode"] == {"options": {"settings": settings}}
