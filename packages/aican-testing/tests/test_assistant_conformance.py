from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from aican_assistant.ports import (
    AgentMessageChunk,
    AssistantPeer,
    Bridge,
    ClipStopRequested,
    Converse,
    Listen,
    ListeningOrder,
    Recording,
    ToolCall,
    ToolCallCompleted,
    ToolCallUpdate,
    TurnEnded,
    TurnStarted,
    Update,
)
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem
from aican_testing.assistant_conformance import (
    BOARD,
    REFUSED,
    WORDS,
    AssistantConformance,
    CallingATool,
    PlayingAClip,
    RunningASubagent,
    Session,
    bridge_of,
    failed,
    misshapen,
    prompted,
    told_as_an_agent,
    told_from_the_history,
    told_within_the_turn,
    turn_unframed,
    unended,
    unfailed,
    unfilled,
    unknown_live_keys,
    unnoticed,
    unplayed,
    unrefused,
    unsaid,
    unstopped,
    untold_subagent,
)


class Refusal:
    def hoist(self) -> None:
        pass

    def lower(self) -> bool:
        return False


@dataclass(frozen=True)
class Peer:
    unanswered_after: float = 1.0

    @property
    def attributes(self) -> dict[str, str]:
        return {}

    @property
    def tool_refusal(self) -> Refusal:
        return Refusal()

    async def serve(self, bridge: Bridge, converse: Converse, /) -> None:
        del bridge, converse


@dataclass(frozen=True)
class Adapter:
    reloadable: frozenset[str] = frozenset({"wait"})

    @property
    def schema(self) -> Schema:
        return {"type": "object", "properties": {"wait": {"type": "number", "description": "A wait."}}}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[AssistantPeer]:
        yield Peer()


class TestAConformingAssistant(AssistantConformance):
    @pytest.fixture
    def assistant_adapter(self) -> Adapter:
        return Adapter()

    @pytest.fixture
    def assistant_section(self) -> Section:
        return {}


def test_something_else_than_an_adapter_does_not_fill_the_port() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]


def test_a_live_key_that_is_no_setting_is_told() -> None:
    assert unknown_live_keys(Adapter(reloadable=frozenset({"other"}))) == [
        "other applies on a reload and is not a setting"
    ]


def test_something_else_than_a_peer_is_told() -> None:
    assert misshapen(object()) == ["what is opened does not fill the port"]


def test_a_wait_that_is_not_positive_is_told() -> None:
    assert misshapen(Peer(unanswered_after=0.0)) == ["the wait for an unanswering assistant is not positive"]


TOOL = CallingATool(tool_call_id="t1", title="Read", content="Done.")


def heard(*updates: Update) -> Session:
    return Session(updates=list(updates))


def said(text: str) -> AgentMessageChunk:
    return AgentMessageChunk(text=text, recording=None, closing=False)


def failing(category: Category) -> Session:
    problem = Problem(category=category, message="gone", detail="status 3")
    return Session(events=[Ready(brick="assistant"), Failed(brick="assistant", problem=problem)])


def test_a_turn_heard_without_its_start_is_told() -> None:
    assert turn_unframed(heard(said("Hi."), TurnEnded(working=False))) != []


def test_a_turn_heard_without_its_end_is_told() -> None:
    assert turn_unframed(heard(TurnStarted(), said("Hi."))) != []


def test_nothing_heard_is_no_turn() -> None:
    assert turn_unframed(heard()) != []


def test_other_words_than_expected_are_told() -> None:
    assert unsaid(heard(said("Hi.")), ["Bye."]) == ["said ['Hi.'] instead of ['Bye.']"]


def test_a_refusal_heard_without_its_announcement_is_told() -> None:
    assert unrefused(heard(said(REFUSED))) != []


SUBAGENT = RunningASubagent(session_id="c1", title="Explore", action="Read", message="Done.", background=True)
MORNING = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)


def test_a_tool_call_of_the_assistant_told_as_an_agent_is_told() -> None:
    assert told_as_an_agent(heard(ToolCall(tool_call_id="t1", title="Read")), TOOL) != []


def test_a_subagent_never_completed_is_told() -> None:
    told = heard(
        ToolCall(tool_call_id="c1", title="Explore"), ToolCallUpdate(tool_call_id="c1", title="Read", at=MORNING)
    )
    assert untold_subagent(told, SUBAGENT) != []


def test_a_subagent_told_in_full_is_not() -> None:
    told = heard(
        ToolCall(tool_call_id="c1", title="Explore"),
        ToolCallUpdate(tool_call_id="c1", title="Read", at=MORNING),
        ToolCallCompleted(tool_call_id="c1", content="Done."),
    )
    assert untold_subagent(told, SUBAGENT) == []


def test_a_background_subagent_completed_within_the_turn_is_told() -> None:
    told = heard(ToolCallCompleted(tool_call_id="c1", content="Done."), TurnEnded(working=False))
    assert told_within_the_turn(told, SUBAGENT) != []


def test_a_new_session_told_twice_is_told() -> None:
    assert unnoticed(heard(said(WORDS.new_session), said(WORDS.new_session)), 1) != []


def test_a_new_session_is_no_reply() -> None:
    assert heard(said(WORDS.new_session), said("Hi.")).spoken == ["Hi."]


def test_an_agent_from_the_history_is_told() -> None:
    assert told_from_the_history(heard(ToolCall(tool_call_id="c1", title="Explore"))) != []


def test_an_assistant_that_died_without_a_failure_is_told() -> None:
    assert unfailed(heard()) == ["the end of the assistant is told as []"]


def test_an_assistant_that_died_as_not_started_is_told() -> None:
    assert unfailed(failing(Category.COULD_NOT_START)) != []


def test_a_closed_session_told_as_failed_is_told() -> None:
    assert failed(failing(Category.STOPPED_WHILE_RUNNING)) != []


@pytest.mark.anyio
async def test_the_bridge_of_a_session_has_a_board_a_ready_voice_and_takes_every_clip() -> None:
    bridge = bridge_of(Session())
    await bridge.check_clip("/clip.wav")
    listened = await bridge.listen(Listen(name="Jazz", shuffled=None, repeat=None))
    controlled = await bridge.control_listening(ListeningOrder.STOP)
    await bridge.until_voice_ready()
    assert (bridge.board(), await bridge.voice_ready()) == (BOARD, True)
    assert (listened.text, controlled.text) == ("listening to Jazz", "stop")


def test_an_agent_prompted_another_number_of_times_is_told() -> None:
    assert prompted(heard(said("1")), 2) != []


def test_an_agent_prompted_as_expected_is_not() -> None:
    assert prompted(heard(said("2")), 2) == []


def test_a_goodbye_that_does_not_end_the_session_is_told() -> None:
    assert unended(heard(said("Bye.")), "Bye.") != []


def test_a_goodbye_that_ends_the_session_is_not() -> None:
    assert unended(heard(AgentMessageChunk(text="Bye.", recording=None, closing=True)), "Bye.") == []


CLIP = PlayingAClip(path="/clips/take.wav", label="Here.")


def test_a_clip_not_played_is_told() -> None:
    assert unplayed(heard(said("Here.")), CLIP) != []


def test_a_clip_played_is_not() -> None:
    played = AgentMessageChunk(
        text="Here.", recording=Recording(name="take.wav", path="/clips/take.wav"), closing=False
    )
    assert unplayed(heard(played), CLIP) == []


def test_a_clip_not_stopped_is_told() -> None:
    assert unstopped(heard()) != []


def test_a_clip_stopped_is_not() -> None:
    assert unstopped(heard(ClipStopRequested())) == []


@pytest.mark.anyio
async def test_a_second_end_of_turn_is_told_apart_from_the_first() -> None:
    session = Session()
    await session.heard(TurnEnded(working=False))
    await session.heard(TurnEnded(working=False))
    assert (session.ended.is_set(), session.ended_again.is_set()) == (True, True)
