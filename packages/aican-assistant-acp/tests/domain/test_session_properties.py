from datetime import UTC, datetime
from typing import Final

from aican_assistant.ports import AgentMessageChunk, ToolCall, ToolCallCompleted, TurnEnded, TurnStarted
from aican_assistant_acp.domain.session import (
    QUIET,
    Answered,
    Asked,
    Billed,
    Called,
    ChildChanged,
    ChildSaid,
    Closed,
    Compacted,
    Compacting,
    Deliver,
    Heard,
    Outcome,
    Prompted,
    Refuse,
    Rejected,
    Remind,
    Said,
    Session,
    Spoke,
    UnsaidLimit,
    UsedTool,
    step,
)
from hypothesis import given
from hypothesis import strategies as st

MORNING: Final = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
WORDS: Final = st.text(alphabet="abc .", min_size=1)
ANSWERED: Final = Answered(stopped=False, limit=UnsaidLimit(ratio=3, floor=120))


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
        reminded = any(isinstance(update, Remind) for update in updates)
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


@given(chunks=st.lists(WORDS))
def test_a_turn_that_says_what_it_writes_is_never_reminded(chunks: list[str]) -> None:
    _, told = played(turn(chunks, chunks))
    assert count(told, Remind) == 0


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


CALLS: Final = st.builds(
    Called,
    tool_call_id=st.sampled_from(["b1", "b2"]),
    title=st.none() | st.just("`sleep 60`"),
    tool=st.sampled_from([None, "Bash", "Agent"]),
    background=st.booleans(),
    status=st.sampled_from([None, "pending", "in_progress", "completed", "failed"]),
    exited=st.booleans(),
)
CALL_EVENTS: Final = st.lists(CALLS | st.just(Billed(reports=False)))


def at_work(told: tuple[Outcome, ...]) -> int:
    return count(told, ToolCall) - count(told, ToolCallCompleted)


@given(events=CALL_EVENTS)
def test_background_commands_are_never_finished_more_often_than_they_started(events: list[Heard]) -> None:
    _, told = played(events)
    assert at_work(told) >= 0


@given(events=CALL_EVENTS)
def test_a_closed_session_leaves_no_background_command_at_work(events: list[Heard]) -> None:
    session, told = played([*events, Closed()])
    assert (at_work(told), session) == (0, QUIET)


@given(spoken_of=st.lists(st.booleans()))
def test_each_background_work_reported_without_a_word_is_reminded_once(spoken_of: list[bool]) -> None:
    reports: list[list[Heard]] = [
        [spoken("Done."), Billed(reports=True)] if aloud else [Billed(reports=True), ANSWERED] for aloud in spoken_of
    ]
    _, told = played([event for report in reports for event in report])
    assert count(told, Remind) == spoken_of.count(False)


USES: Final = st.lists(st.builds(UsedTool, speaking=st.booleans()))
ASKED: Final = Asked(words=("Hello.",))


def refusals(told: tuple[Outcome, ...]) -> list[Refuse]:
    return [update for update in told if isinstance(update, Refuse)]


@given(uses=USES)
def test_no_tool_is_refused_once_the_assistant_has_spoken(uses: list[UsedTool]) -> None:
    _, told = played([ASKED, spoken("Let me look."), *uses])
    assert refusals(told) == []


@given(uses=USES, answers=st.integers(min_value=0, max_value=3))
def test_the_words_are_told_again_at_most_once_a_turn(uses: list[UsedTool], answers: int) -> None:
    _, told = played([ASKED, *uses, *[ANSWERED] * answers, *uses])
    assert sum(refusal.told for refusal in refusals(told)) <= 1


@given(uses=USES)
def test_a_turn_whose_tools_were_refused_ends_once_each_of_its_prompts_is_answered(uses: list[UsedTool]) -> None:
    session, told = played([ASKED, *uses])
    prompts = 1 + sum(refusal.told for refusal in refusals(told))
    ended, _ = played_from(session, [ANSWERED] * prompts)
    assert ended == QUIET


def written_then_rejected(texts: list[str], *, reported: bool) -> list[Heard]:
    background: list[Heard] = [Billed(reports=True)] if reported else []
    return [Prompted(), *background, *(Said(text=text) for text in texts), Rejected(text="Failed.")]


@given(texts=st.lists(WORDS), reported=st.booleans())
def test_a_rejected_prompt_never_reminds_the_agent(texts: list[str], *, reported: bool) -> None:
    _, told = played(written_then_rejected(texts, reported=reported))
    assert count(told, Remind) == 0


COMPACTING: Final = Compacting(text="One moment.")
COMPACTED: Final = Compacted(text="I am back.", stopped=False)


def delivered(told: tuple[Outcome, ...]) -> tuple[str, ...]:
    return tuple(word for update in told if isinstance(update, Deliver) for word in update.words)


@given(texts=st.lists(WORDS))
def test_every_word_said_during_a_compaction_is_delivered_once_in_order(texts: list[str]) -> None:
    _, told = played([COMPACTING, *(Asked(words=(text,)) for text in texts), COMPACTED])
    assert delivered(told) == tuple(texts)


def compacted_while_asked(texts: list[str]) -> list[Heard]:
    answered: list[Heard] = [ANSWERED] if texts else []
    return [COMPACTING, *(Asked(words=(text,)) for text in texts), COMPACTED, *answered]


@given(texts=st.lists(WORDS))
def test_a_compaction_outside_a_turn_starts_and_ends_one_turn(texts: list[str]) -> None:
    _, told = played(compacted_while_asked(texts))
    assert (count(told, TurnStarted), count(told, TurnEnded)) == (1, 1)


@given(times=st.integers(min_value=1, max_value=5))
def test_a_compaction_is_said_once_however_often_it_is_told(times: int) -> None:
    _, told = played([COMPACTING] * times)
    assert heard_aloud(told) == ["One moment."]
