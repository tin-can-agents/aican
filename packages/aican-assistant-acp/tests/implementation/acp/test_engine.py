import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import anyio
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
from aican_assistant.ports import (
    AcceptedTools,
    Assistant,
    Bridge,
    Prompt,
    ToolCall,
    ToolCallCompleted,
    ToolServer,
)
from aican_assistant_acp.adapter import AcpAssistantAdapter
from aican_assistant_acp.domain.action import Hidden
from aican_assistant_acp.domain.permission import Option, Request
from aican_assistant_acp.domain.session import Billed, Called, ChildActed, ChildChanged, ChildSaid, Said
from aican_assistant_acp.implementation.acp.engine import heard_of, request_of
from aican_kernel.adapter import Context, Section
from aican_kernel.events import Ready
from aican_kernel.problems import Category
from aican_testing.acp_agent import SESSION_ID, launch
from aican_testing.assistant_conformance import ACCEPTED, WAIT, WORDS, Session, bridge_of
from hypothesis import given
from hypothesis import strategies as st

pytestmark = pytest.mark.anyio

MORNING: Final = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
HELLO: Final = Prompt(text="Hello.", interrupted=True, failure=None, notes=())
HIDDEN: Final = Hidden(command=WORDS.command_action, search=WORDS.search_action, web=WORDS.web_action)
MARKER: Final = "Zq7xMarker"
HIDDEN_KINDS: Final[tuple[ToolKind, ...]] = ("execute", "search", "fetch")

type Talk = Callable[[Session, Assistant], Awaitable[None]]


def hidden_call(title: str, kind: ToolKind, *, started: bool) -> ToolCallStart | ToolCallProgress:
    if started:
        return ToolCallStart(tool_call_id="t1", title=title, kind=kind, session_update="tool_call")
    return ToolCallProgress(tool_call_id="t1", title=title, kind=kind, session_update="tool_call_update")


def section_of(script: dict[str, object], saved: Path) -> Section:
    command, args = launch(script)
    return {"command": command, "args": list(args), "session_file": str(saved / "session")}


async def prompted(session: Session, assistant: Assistant) -> None:
    await assistant.prompt(HELLO)
    await session.ended.wait()
    await assistant.close()


async def left(session: Session, assistant: Assistant) -> None:
    await assistant.prompt(HELLO)
    await session.ended.wait()


async def told(session: Session, assistant: Assistant) -> None:
    await assistant.tell("News.")
    await session.ended.wait()
    await assistant.close()


async def stopped_then_prompted(session: Session, assistant: Assistant, stop: Callable[[], None]) -> None:
    stop()
    await anyio.lowlevel.checkpoint()
    await prompted(session, assistant)


async def nothing(_session: Session, _assistant: Assistant) -> None:
    await anyio.lowlevel.checkpoint()


def same(bridge: Bridge) -> Bridge:
    return bridge


def voiceless(bridge: Bridge) -> Bridge:
    return replace(bridge, voice_ready=never)


def never_voiced(bridge: Bridge) -> Bridge:
    return replace(bridge, until_voice_ready=never_ready)


async def held(
    section: Section,
    talk: Talk,
    *,
    accepted: AcceptedTools = ACCEPTED,
    stopping: bool = False,
    bridged: Callable[[Bridge], Bridge] = same,
) -> Session:
    session = Session()
    context = Context(brick="assistant", clock=time.monotonic, publish=session.publish)
    async with AcpAssistantAdapter().opened(section, context) as peer:

        async def converse(assistant: Assistant) -> None:
            if stopping:
                await stopped_then_prompted(session, assistant, peer.tool_refusal.hoist)
            else:
                await talk(session, assistant)

        with anyio.fail_after(WAIT):
            await peer.serve(bridged(replace(bridge_of(session), accepted=accepted)), converse)
    return session


async def test_an_agent_left_without_a_goodbye_is_quit_and_its_session_kept(tmp_path: Path) -> None:
    section = section_of({"turn": [{"say": "Hi."}]}, tmp_path)

    async def cut(session: Session, assistant: Assistant) -> None:
        await left(session, assistant)
        scope.cancel()

    with anyio.CancelScope() as scope:
        _ = await held(section, cut)
    assert (scope.cancelled_caught, (tmp_path / "session").exists()) == (True, True)


async def test_the_accepted_servers_are_declared_to_the_agent_under_their_own_names(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"servers": True}]}, tmp_path), prompted)
    assert session.spoken == ["voice, tool-notes"]


async def test_what_the_agent_says_is_told_with_the_folder_of_its_session(tmp_path: Path) -> None:
    section = {**section_of({"turn": [{"write": "Done."}]}, tmp_path), "directory": str(tmp_path)}
    session = await held(section, prompted)
    assert {output.directory for output in session.outputs} == {str(tmp_path)}


async def test_a_prompt_reaches_the_agent_with_its_meta(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"echo": True}]}, tmp_path), prompted)
    assert session.spoken == ['Hello. {"interrupted": "true"}']


async def test_only_the_variables_named_pass_from_the_bridge_s_environment_to_the_agent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AICAN_PASSED_ON", "here")
    monkeypatch.setenv("AICAN_KEPT_BACK", "secret")
    script: dict[str, object] = {"turn": [{"environment": ["AICAN_PASSED_ON", "AICAN_KEPT_BACK"]}]}
    session = await held({**section_of(script, tmp_path), "inherited": ["AICAN_PASSED_ON"]}, prompted)
    assert session.spoken == ['{"AICAN_PASSED_ON": "here", "AICAN_KEPT_BACK": null}']


async def test_what_the_bridge_tells_reaches_the_agent_as_a_prompt(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"echo": True}]}, tmp_path), told)
    assert session.spoken == ["News. {}"]


async def test_a_stop_cancels_the_work_of_the_agent(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"cancelled": True}]}, tmp_path), prompted, stopping=True)
    assert session.spoken == ["cancelled"]


async def test_the_agent_is_ready_once_its_session_is_open(tmp_path: Path) -> None:
    session = await held(section_of({"turn": []}, tmp_path), prompted)
    assert session.events == [Ready(brick="assistant")]


async def test_a_prompt_the_agent_refuses_ends_its_turn(tmp_path: Path) -> None:
    session = await held(section_of({"refuses": True}, tmp_path), prompted)
    assert session.spoken == []


async def test_an_agent_that_cannot_close_its_session_is_ended_all_the_same(tmp_path: Path) -> None:
    session = await held(section_of({"closes": False, "turn": []}, tmp_path), prompted)
    assert session.failures == []


async def test_a_conversation_that_ends_ends_the_agent(tmp_path: Path) -> None:
    session = await held(section_of({"turn": []}, tmp_path), nothing)
    assert session.failures == []


async def test_an_agent_that_ends_once_its_session_is_closed_has_not_failed(tmp_path: Path) -> None:
    session = await held(section_of({"closes": "exit", "turn": []}, tmp_path), prompted)
    assert session.failures == []


async def test_a_thought_of_the_agent_is_not_said_aloud(tmp_path: Path) -> None:
    thought = {"sessionUpdate": "agent_thought_chunk", "content": {"type": "text", "text": "hmm"}}
    session = await held(section_of({"turn": [{"update": thought}, {"say": "Done."}]}, tmp_path), prompted)
    assert session.spoken == ["Done."]


async def test_a_call_to_a_server_the_bridge_does_not_serve_is_not_said(tmp_path: Path) -> None:
    session = await held(section_of({"server": "elsewhere", "turn": [{"say": "Hi."}]}, tmp_path), prompted)
    assert session.spoken == []


async def test_an_agent_that_takes_mcp_servers_neither_over_acp_nor_over_http_could_not_start(tmp_path: Path) -> None:
    session = await held(section_of({"mcp": "none"}, tmp_path), prompted)
    assert session.failures == [Category.COULD_NOT_START]


async def test_an_agent_that_takes_mcp_servers_over_http_only_reaches_the_bridges_server_over_http(
    tmp_path: Path,
) -> None:
    turn: list[object] = [{"servers": True}, {"instructions": True}, {"say": "Hello."}]
    session = await held(section_of({"mcp": "http", "turn": turn}, tmp_path), prompted)
    assert session.spoken == ["voice, tool-notes", WORDS.instructions, "Hello."]


async def test_a_reply_while_the_voice_does_not_answer_is_not_said(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"say": "Hi."}]}, tmp_path), prompted, bridged=voiceless)
    assert session.spoken == []


async def test_a_refused_tool_whose_request_offers_no_way_to_reject_is_cancelled(tmp_path: Path) -> None:
    asked = {"title": "`rm notes`", "kind": "execute", "rawInput": {"command": "rm notes"}}
    allowing = [{"optionId": "allow", "name": "Allow", "kind": "allow_once"}]
    step = {"ask": asked, "options": allowing, "granted": "ran", "refused": "not run"}
    session = await held(section_of({"turn": [step]}, tmp_path), prompted)
    assert session.spoken == ["rm is refused", "not run"]


async def test_an_agent_of_another_protocol_could_not_start(tmp_path: Path) -> None:
    session = await held(section_of({"protocol": 2}, tmp_path), prompted)
    assert session.failures == [Category.COULD_NOT_START]


async def test_an_agent_that_cannot_be_launched_could_not_start() -> None:
    session = await held({"command": "/nonexistent/agent"}, prompted)
    assert session.failures == [Category.COULD_NOT_START]


@pytest.mark.parametrize("names", [("…",), ("my notes", "My-Notes")])
async def test_accepted_tools_that_cannot_each_have_their_server_could_not_start(
    names: tuple[str, ...], tmp_path: Path
) -> None:
    servers = tuple(ToolServer(name=name, command="serve", args=()) for name in names)
    session = await held(
        section_of({}, tmp_path), prompted, accepted=AcceptedTools(servers=servers, commands=(), secrets=())
    )
    assert session.failures == [Category.COULD_NOT_START]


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


async def noted(session: Session, assistant: Assistant) -> None:
    await assistant.prompt(Prompt(text="Hello.", interrupted=False, failure=None, notes=("The music was paused.",)))
    await session.ended.wait()
    await assistant.close()


async def test_the_notes_of_the_bridge_reach_the_agent_before_the_words(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"echo": True}]}, tmp_path), noted)
    assert session.spoken == ["The music was paused. Hello. {}"]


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


def reporting() -> dict[str, object]:
    return {
        "turn": [
            {"update": billed({"kind": "task-notification"})},
            {"count": {"question": WORDS.unreported, "text": ""}},
        ]
    }


async def test_a_background_work_that_ends_without_a_word_reminds_the_agent_of_its_result(tmp_path: Path) -> None:
    session = await held(section_of(reporting(), tmp_path), prompted)
    assert session.spoken == ["1"]


async def test_a_background_work_that_ends_after_a_stop_reminds_the_agent_of_nothing(tmp_path: Path) -> None:
    session = await held(section_of(reporting(), tmp_path), prompted, stopping=True)
    assert session.spoken == []


def test_a_usage_without_a_cost_bills_nothing() -> None:
    assert heard_of(UsageUpdate(used=1, size=2, session_update="usage_update"), MORNING, None, HIDDEN) is None


def counted_work(session: Session) -> list[object]:
    return [update for update in session.updates if isinstance(update, ToolCall | ToolCallCompleted)]


@given(before=st.text(), after=st.text(), kind=st.sampled_from(HIDDEN_KINDS), started=st.booleans())
def test_no_part_of_a_hidden_call_of_the_assistant_itself_leaves_the_adapter(
    before: str, after: str, kind: ToolKind, *, started: bool
) -> None:
    call = hidden_call(f"{before}{MARKER}{after}", kind, started=started)
    assert MARKER not in repr(heard_of(call, MORNING, None, HIDDEN))


async def test_a_command_the_agent_leaves_in_the_background_is_at_work_until_its_session_closes(
    tmp_path: Path,
) -> None:
    launched: list[object] = [{"update": {**BACKGROUND_CALL, "status": "pending"}}, {"update": BACKGROUND_CALL}]
    session = await held(section_of({"turn": launched}, tmp_path), prompted)
    assert counted_work(session) == [
        ToolCall(tool_call_id="b1", title=WORDS.command_action),
        ToolCallCompleted(tool_call_id="b1", content=""),
    ]


async def test_the_agent_is_asked_for_the_end_of_the_terminals_of_its_commands(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"client_meta": True}]}, tmp_path), prompted)
    assert session.spoken == ['{"terminal_output": true}']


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


async def test_the_session_opened_is_saved_for_the_next_start(tmp_path: Path) -> None:
    _ = await held(section_of({"turn": []}, tmp_path), left)
    assert (tmp_path / "session").read_text(encoding="utf-8") == f"{SESSION_ID}\n"


async def test_the_session_closed_by_a_goodbye_is_not_kept_for_the_next_start(tmp_path: Path) -> None:
    _ = await held(section_of({"turn": []}, tmp_path), prompted)
    assert not (tmp_path / "session").exists()


async def test_a_saved_session_of_an_agent_that_reloads_none_starts_anew_and_is_told(tmp_path: Path) -> None:
    _ = (tmp_path / "session").write_text(SESSION_ID, encoding="utf-8")
    session = await held(section_of({"turn": []}, tmp_path), prompted)
    assert session.notices == 1


async def never_ready() -> None:
    await anyio.sleep_forever()


async def never() -> bool:
    await anyio.lowlevel.checkpoint()
    return False


async def test_a_new_session_is_not_told_before_the_voice_is_ready(tmp_path: Path) -> None:
    _ = (tmp_path / "session").write_text(SESSION_ID, encoding="utf-8")
    session = await held(section_of({"turn": [{"say": "Hi."}]}, tmp_path), prompted, bridged=never_voiced)
    assert (session.spoken, session.notices) == (["Hi."], 0)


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


def asking_to_run(raw_input: dict[str, object]) -> dict[str, object]:
    asked = {"title": "`ls`", "kind": "execute", "rawInput": raw_input}
    return {"turn": [{"ask": asked, "granted": "ran", "refused": "not run"}, {"echo": True}]}


async def test_a_foreground_command_of_the_main_agent_without_a_timeout_is_refused_and_handed_out(
    tmp_path: Path,
) -> None:
    session = await held(section_of(asking_to_run({"command": "ls"}), tmp_path), prompted)
    assert session.spoken == [
        "not run",
        'Hello. {"interrupted": "true"}',
        "not run",
        "Hand it out within 3 s. {}",
    ]


async def test_a_foreground_command_of_the_main_agent_within_the_limit_runs(tmp_path: Path) -> None:
    session = await held(section_of(asking_to_run({"command": "ls", "timeout": 2000}), tmp_path), prompted)
    assert session.spoken == ["ran", 'Hello. {"interrupted": "true"}']


async def test_the_sign_in_status_the_agent_tells_is_no_error(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    notification = {"method": "auth/status_update", "params": {"state": "authenticated"}}
    _ = await held(section_of({"turn": [{"notification": notification}, {"echo": True}]}, tmp_path), prompted)
    assert [record.getMessage() for record in caplog.records if record.name == "acp.connection"] == []


SETTINGS: Final = {"autoCompactEnabled": True, "autoCompactWindow": 200000}
META: Final = '{"claudeCode": {"options": {"settings": {"autoCompactEnabled": true, "autoCompactWindow": 200000}}}}'


def with_settings(script: dict[str, object], saved: Path) -> Section:
    return {**section_of(script, saved), "settings": SETTINGS}


async def test_a_new_session_carries_the_settings_of_the_session(tmp_path: Path) -> None:
    session = await held(with_settings({"turn": [{"meta": True}]}, tmp_path), prompted)
    assert session.spoken == [META]


async def test_a_loaded_session_carries_the_settings_of_the_session(tmp_path: Path) -> None:
    _ = (tmp_path / "session").write_text(SESSION_ID, encoding="utf-8")
    session = await held(with_settings({"loads": True, "turn": [{"meta": True}]}, tmp_path), prompted)
    assert session.spoken == [META]


async def test_a_resumed_session_carries_the_settings_of_the_session(tmp_path: Path) -> None:
    _ = (tmp_path / "session").write_text(SESSION_ID, encoding="utf-8")
    session = await held(with_settings({"resumes": True, "turn": [{"meta": True}]}, tmp_path), prompted)
    assert session.spoken == [META]


async def test_a_session_without_settings_carries_no_meta(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"meta": True}]}, tmp_path), prompted)
    assert session.spoken == ["null"]
