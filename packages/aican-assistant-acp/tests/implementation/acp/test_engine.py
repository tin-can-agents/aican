import asyncio
from datetime import UTC, datetime
from typing import Final

import pytest
from acp.schema import (
    AgentMessageChunk,
    AgentThoughtChunk,
    Cost,
    ImageContentBlock,
    PermissionOption,
    SessionUpdateSubagentUpdate,
    TextContentBlock,
    ToolCallProgress,
    ToolCallStart,
    ToolCallUpdate,
    ToolKind,
    UsageUpdate,
)
from aican_assistant_acp.domain.action import Hidden
from aican_assistant_acp.domain.permission import Option, Request
from aican_assistant_acp.domain.session import Billed, Called, ChildActed, ChildChanged, ChildSaid, Said
from aican_assistant_acp.implementation.acp.engine import compaction_log, heard_of, logged_lines, request_of
from aican_testing.assistant_conformance import WORDS
from hypothesis import given
from hypothesis import strategies as st

MORNING: Final = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
SHORT_LIMIT: Final = 8


HIDDEN: Final = Hidden(command=WORDS.command_action, search=WORDS.search_action, web=WORDS.web_action)


MARKER: Final = "Zq7xMarker"


HIDDEN_KINDS: Final[tuple[ToolKind, ...]] = ("execute", "search", "fetch")


def hidden_call(title: str, kind: ToolKind, *, started: bool) -> ToolCallStart | ToolCallProgress:
    if started:
        return ToolCallStart(tool_call_id="t1", title=title, kind=kind, session_update="tool_call")
    return ToolCallProgress(tool_call_id="t1", title=title, kind=kind, session_update="tool_call_update")


def test_a_thought_of_the_agent_is_not_said() -> None:
    thought = AgentThoughtChunk(content=TextContentBlock(text="hmm", type="text"), session_update="agent_thought_chunk")
    assert heard_of(thought, MORNING, None, HIDDEN) is None


def test_a_chunk_that_is_not_text_says_nothing() -> None:
    image = ImageContentBlock(data="", mime_type="image/png", type="image")
    chunk = AgentMessageChunk(content=image, session_update="agent_message_chunk")
    assert heard_of(chunk, MORNING, None, HIDDEN) == Said(text="")


def test_a_bare_change_of_a_tool_call_of_the_assistant_itself_tells_only_its_id() -> None:
    assert heard_of(
        ToolCallProgress(tool_call_id="t1", session_update="tool_call_update"), MORNING, None, HIDDEN
    ) == Called(tool_call_id="t1", title=None, tool=None, background=False, status=None, exited=False)


BACKGROUND_CALL: Final = {
    "sessionUpdate": "tool_call_update",
    "toolCallId": "b1",
    "title": "`sleep 60`",
    "status": "completed",
    "rawInput": {"command": "sleep 60", "description": "Wait", "run_in_background": True},
    "_meta": {"claudeCode": {"toolName": "Bash"}},
}


def test_a_command_of_the_assistant_itself_tells_its_tool_and_its_background_under_the_name_of_a_command() -> None:
    assert heard_of(ToolCallProgress.model_validate(BACKGROUND_CALL), MORNING, None, HIDDEN) == Called(
        tool_call_id="b1",
        title=WORDS.command_action,
        tool="Bash",
        background=True,
        status="completed",
        exited=False,
    )


def test_a_web_page_fetched_by_the_assistant_itself_is_called_without_its_address() -> None:
    started = ToolCallStart(
        tool_call_id="t1", title="Fetch https://example.org/?token=abc", kind="fetch", session_update="tool_call"
    )
    assert heard_of(started, MORNING, None, HIDDEN) == Called(
        tool_call_id="t1", title=WORDS.web_action, tool=None, background=False, status=None, exited=False
    )


def test_the_end_of_a_command_s_terminal_is_its_exit() -> None:
    update = {
        "sessionUpdate": "tool_call_update",
        "toolCallId": "b1",
        "_meta": {"terminal_exit": {"terminal_id": "b1"}},
    }
    assert heard_of(ToolCallProgress.model_validate(update), MORNING, None, HIDDEN) == Called(
        tool_call_id="b1", title=None, tool=None, background=False, status=None, exited=True
    )


def test_a_tool_call_started_by_the_assistant_itself_is_called() -> None:
    started = ToolCallStart(tool_call_id="t1", title="Read notes.md", session_update="tool_call")
    assert heard_of(started, MORNING, None, HIDDEN) == Called(
        tool_call_id="t1",
        title="Read notes.md",
        tool=None,
        background=False,
        status=None,
        exited=False,
    )


@pytest.mark.parametrize("meta", [{"claudeCode": "Bash"}, {"claudeCode": {"toolName": 1}}])
def test_a_tool_name_that_is_no_text_is_no_tool(meta: dict[str, object]) -> None:
    update = {"sessionUpdate": "tool_call_update", "toolCallId": "b1", "_meta": meta}
    assert heard_of(ToolCallProgress.model_validate(update), MORNING, None, HIDDEN) == Called(
        tool_call_id="b1", title=None, tool=None, background=False, status=None, exited=False
    )


def test_the_usage_of_a_turn_that_ends_with_its_cost_bills_it() -> None:
    usage = UsageUpdate(used=1, size=2, cost=Cost(amount=0.1, currency="USD"), session_update="usage_update")
    assert heard_of(usage, MORNING, None, HIDDEN) == Billed(reports=False)


def billed(origin: object) -> dict[str, object]:
    return {
        "sessionUpdate": "usage_update",
        "used": 1,
        "size": 2,
        "cost": {"amount": 0.1, "currency": "USD"},
        "_meta": {"_claude/origin": origin},
    }


def test_a_turn_opened_by_the_end_of_a_background_work_is_billed_as_its_report() -> None:
    usage = UsageUpdate.model_validate(billed({"kind": "task-notification"}))
    assert heard_of(usage, MORNING, None, HIDDEN) == Billed(reports=True)


@pytest.mark.parametrize("origin", ["human", {"kind": "peer"}, {"kind": "task-notification", "subkind": "cron"}])
def test_a_turn_opened_by_anything_else_is_billed_as_no_report(origin: object) -> None:
    usage = UsageUpdate.model_validate(billed(origin))
    assert heard_of(usage, MORNING, None, HIDDEN) == Billed(reports=False)


def test_a_usage_without_a_cost_bills_nothing() -> None:
    assert heard_of(UsageUpdate(used=1, size=2, session_update="usage_update"), MORNING, None, HIDDEN) is None


@given(before=st.text(), after=st.text(), kind=st.sampled_from(HIDDEN_KINDS), started=st.booleans())
def test_no_part_of_a_hidden_call_of_the_assistant_itself_leaves_the_adapter(
    before: str, after: str, kind: ToolKind, *, started: bool
) -> None:
    call = hidden_call(f"{before}{MARKER}{after}", kind, started=started)
    assert MARKER not in repr(heard_of(call, MORNING, None, HIDDEN))


def test_what_a_child_session_says_is_its_own() -> None:
    chunk = AgentMessageChunk(content=TextContentBlock(text="Done.", type="text"), session_update="agent_message_chunk")
    assert heard_of(chunk, MORNING, "c1", HIDDEN) == ChildSaid(session_id="c1", text="Done.")


def test_a_tool_call_of_a_child_session_is_its_latest_action() -> None:
    started = ToolCallStart(tool_call_id="t1", title="Read notes.md", session_update="tool_call")
    assert heard_of(started, MORNING, "c1", HIDDEN) == ChildActed(session_id="c1", title="Read notes.md", at=MORNING)


def test_a_shell_command_of_a_child_session_is_named_without_its_text() -> None:
    started = ToolCallStart(tool_call_id="t1", title="export TOKEN=abc", kind="execute", session_update="tool_call")
    assert heard_of(started, MORNING, "c1", HIDDEN) == ChildActed(
        session_id="c1", title=WORDS.command_action, at=MORNING
    )


def test_a_tool_call_of_a_child_session_that_turns_out_a_shell_command_is_named_without_its_text() -> None:
    progress = ToolCallProgress(
        tool_call_id="t1", title="export TOKEN=abc", kind="execute", session_update="tool_call_update"
    )
    assert heard_of(progress, MORNING, "c1", HIDDEN) == ChildActed(
        session_id="c1", title=WORDS.command_action, at=MORNING
    )


def test_a_new_title_of_a_tool_call_of_a_child_session_that_gives_no_kind_is_named_as_a_command() -> None:
    progress = ToolCallProgress(tool_call_id="t1", title="export TOKEN=abc", session_update="tool_call_update")
    assert heard_of(progress, MORNING, "c1", HIDDEN) == ChildActed(
        session_id="c1", title=WORDS.command_action, at=MORNING
    )


def test_a_search_of_a_child_session_is_named_without_its_pattern() -> None:
    started = ToolCallStart(tool_call_id="t1", title='grep -n "abc" .env', kind="search", session_update="tool_call")
    assert heard_of(started, MORNING, "c1", HIDDEN) == ChildActed(
        session_id="c1", title=WORDS.search_action, at=MORNING
    )


def test_a_web_page_fetched_by_a_child_session_is_named_without_its_address() -> None:
    started = ToolCallStart(
        tool_call_id="t1", title="Fetch https://example.org/?token=abc", kind="fetch", session_update="tool_call"
    )
    assert heard_of(started, MORNING, "c1", HIDDEN) == ChildActed(session_id="c1", title=WORDS.web_action, at=MORNING)


def test_a_web_search_of_a_child_session_is_named_without_its_query() -> None:
    progress = ToolCallProgress(
        tool_call_id="t1", title='Search "abc reset"', kind="fetch", session_update="tool_call_update"
    )
    assert heard_of(progress, MORNING, "c1", HIDDEN) == ChildActed(session_id="c1", title=WORDS.web_action, at=MORNING)


@given(before=st.text(), after=st.text(), kind=st.sampled_from(HIDDEN_KINDS), started=st.booleans())
def test_no_part_of_a_hidden_call_of_a_child_session_leaves_the_adapter(
    before: str, after: str, kind: ToolKind, *, started: bool
) -> None:
    call = hidden_call(f"{before}{MARKER}{after}", kind, started=started)
    assert MARKER not in repr(heard_of(call, MORNING, "c1", HIDDEN))


def test_a_change_of_a_tool_call_of_a_child_session_without_a_title_is_no_action() -> None:
    assert (
        heard_of(ToolCallProgress(tool_call_id="t1", session_update="tool_call_update"), MORNING, "c1", HIDDEN) is None
    )


def test_a_thought_of_a_child_session_is_nothing() -> None:
    thought = AgentThoughtChunk(content=TextContentBlock(text="hmm", type="text"), session_update="agent_thought_chunk")
    assert heard_of(thought, MORNING, "c1", HIDDEN) is None


def test_a_child_session_without_a_title_is_labelled_by_its_description() -> None:
    update = SessionUpdateSubagentUpdate(session_id="c1", description="Explore", session_update="subagent_update")
    assert heard_of(update, MORNING, None, HIDDEN) == ChildChanged(session_id="c1", label="Explore", state=None)


def test_the_work_state_of_a_child_session_is_read() -> None:
    update = SessionUpdateSubagentUpdate.model_validate(
        {"sessionUpdate": "subagent_update", "sessionId": "c1", "title": "Explore", "state": {"state": "running"}}
    )
    assert heard_of(update, MORNING, None, HIDDEN) == ChildChanged(session_id="c1", label="Explore", state="running")


def test_a_request_whose_input_is_no_table_has_no_command() -> None:
    tool_call = ToolCallUpdate(tool_call_id="t1", kind="execute", raw_input="ls")
    options = [PermissionOption(option_id="no", name="No", kind="reject_once")]
    assert request_of(tool_call, options, main=True) == Request(
        title="",
        kind="execute",
        command=None,
        options=(Option(option_id="no", kind="reject_once"),),
        main=True,
        background=False,
        timeout=None,
    )


def asked_with(raw_input: dict[str, object]) -> Request:
    return request_of(ToolCallUpdate(tool_call_id="t1", kind="execute", raw_input=raw_input), [], main=False)


def test_the_timeout_of_a_command_is_read_in_seconds_from_its_milliseconds() -> None:
    assert asked_with({"command": "ls", "timeout": 2500}).timeout == 2.5


@pytest.mark.parametrize("timeout", ["2500", True, None])
def test_a_timeout_that_is_no_number_is_no_timeout(timeout: object) -> None:
    assert asked_with({"command": "ls", "timeout": timeout}).timeout is None


def test_a_command_asked_to_run_in_the_background_is_read_as_such() -> None:
    assert asked_with({"command": "ls", "run_in_background": True}).background


def test_a_command_with_a_background_flag_that_is_not_true_runs_in_the_foreground() -> None:
    assert not asked_with({"command": "ls", "run_in_background": "yes"}).background


def test_whose_request_it_is_comes_from_its_caller() -> None:
    assert not asked_with({"command": "ls"}).main


def test_a_compaction_completed_is_logged_with_its_duration() -> None:
    assert compaction_log("completed", None, 12.34) == "the agent compacted its context in 12.3 s"


def test_a_compaction_failed_is_logged_with_its_duration_and_its_error() -> None:
    assert compaction_log("failed", "too long", 2) == "the agent failed to compact its context after 2.0 s: too long"


def test_a_compaction_cancelled_is_logged_with_its_duration() -> None:
    assert compaction_log("cancelled", None, 0.5) == "the agent's compaction of its context ended cancelled after 0.5 s"


def error_output(data: bytes) -> asyncio.StreamReader:
    errors = asyncio.StreamReader(limit=SHORT_LIMIT)
    errors.feed_data(data)
    errors.feed_eof()
    return errors


@pytest.mark.anyio
async def test_a_line_of_the_agent_s_error_output_too_long_to_log_is_skipped(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    await logged_lines(error_output(b"a line far too long\nshort\n"))
    assert [record.getMessage() for record in caplog.records] == [
        "the agent wrote a line on its error output too long to log",
        "the agent wrote on its error output: short",
    ]
