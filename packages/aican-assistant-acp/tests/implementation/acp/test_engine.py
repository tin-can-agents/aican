import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Final

import anyio
import pytest
from acp.schema import (
    AgentMessageChunk,
    AgentThoughtChunk,
    ContentToolCallContent,
    ImageContentBlock,
    PermissionOption,
    TextContentBlock,
    ToolCallProgress,
    ToolCallUpdate,
)
from aican_assistant.ports import AcceptedTools, Assistant, Prompt, ToolServer
from aican_assistant_acp.adapter import AcpAssistantAdapter
from aican_assistant_acp.domain.permission import Option, Request
from aican_assistant_acp.domain.session import Said, ToolChanged
from aican_assistant_acp.implementation.acp.engine import heard_of, request_of
from aican_kernel.adapter import Context, Section
from aican_kernel.events import Ready
from aican_kernel.problems import Category
from aican_testing.acp_agent import launch
from aican_testing.assistant_conformance import ACCEPTED, WAIT, Session, bridge_of

pytestmark = pytest.mark.anyio

MORNING: Final = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
HELLO: Final = Prompt(text="Hello.", interrupted=True, acknowledgement="Yes.", failure=None)

type Talk = Callable[[Session, Assistant], Awaitable[None]]


def section_of(script: dict[str, object]) -> Section:
    command, args = launch(script)
    return {"command": command, "args": list(args)}


async def prompted(session: Session, assistant: Assistant) -> None:
    await assistant.prompt(HELLO)
    await session.ended.wait()
    await assistant.close()


async def told(session: Session, assistant: Assistant) -> None:
    await assistant.tell("News.")
    await session.ended.wait()
    await assistant.close()


async def stopped_then_prompted(session: Session, assistant: Assistant, stop: Callable[[], None]) -> None:
    stop()
    await anyio.sleep(0.2)
    await prompted(session, assistant)


async def nothing(_session: Session, _assistant: Assistant) -> None:
    await anyio.lowlevel.checkpoint()


async def held(section: Section, talk: Talk, *, accepted: AcceptedTools = ACCEPTED, stopping: bool = False) -> Session:
    session = Session()
    context = Context(brick="assistant", clock=time.monotonic, publish=session.publish)
    async with AcpAssistantAdapter().opened(section, context) as peer:

        async def converse(assistant: Assistant) -> None:
            if stopping:
                await stopped_then_prompted(session, assistant, peer.tool_refusal.hoist)
            else:
                await talk(session, assistant)

        with anyio.fail_after(WAIT):
            await peer.serve(replace(bridge_of(session), accepted=accepted), converse)
    return session


async def test_the_accepted_servers_are_declared_to_the_agent_under_their_own_names() -> None:
    session = await held(section_of({"turn": [{"servers": True}]}), prompted)
    assert session.spoken == ["tool-notes"]


async def test_a_prompt_reaches_the_agent_with_its_meta() -> None:
    session = await held(section_of({"turn": [{"echo": True}]}), prompted)
    assert session.spoken == ['Hello. {"acknowledgement": "Yes.", "interrupted": "true"}']


async def test_what_the_bridge_tells_reaches_the_agent_as_a_prompt() -> None:
    session = await held(section_of({"turn": [{"echo": True}]}), told)
    assert session.spoken == ["News. {}"]


async def test_a_stop_cancels_the_work_of_the_agent() -> None:
    session = await held(section_of({"turn": [{"cancelled": True}]}), prompted, stopping=True)
    assert session.spoken == ["cancelled"]


async def test_the_agent_is_ready_once_its_session_is_open() -> None:
    session = await held(section_of({"turn": []}), prompted)
    assert session.events == [Ready(brick="assistant")]


async def test_a_prompt_the_agent_refuses_ends_its_turn() -> None:
    session = await held(section_of({"refuses": True}), prompted)
    assert session.spoken == []


async def test_an_agent_that_cannot_close_its_session_is_ended_all_the_same() -> None:
    session = await held(section_of({"closes": False, "turn": []}), prompted)
    assert session.failures == []


async def test_a_conversation_that_ends_ends_the_agent() -> None:
    session = await held(section_of({"turn": []}), nothing)
    assert session.failures == []


async def test_an_agent_that_ends_once_its_session_is_closed_has_not_failed() -> None:
    session = await held(section_of({"closes": "exit", "turn": []}), prompted)
    assert session.failures == []


async def test_a_thought_of_the_agent_is_not_said_aloud() -> None:
    thought = {"sessionUpdate": "agent_thought_chunk", "content": {"type": "text", "text": "hmm"}}
    session = await held(section_of({"turn": [{"update": thought}, {"say": "Done."}]}), prompted)
    assert session.spoken == ["Done."]


async def test_a_refused_tool_whose_request_offers_no_way_to_reject_is_cancelled() -> None:
    asked = {"title": "`rm notes`", "kind": "execute", "rawInput": {"command": "rm notes"}}
    allowing = [{"optionId": "allow", "name": "Allow", "kind": "allow_once"}]
    step = {"ask": asked, "options": allowing, "granted": "ran", "refused": "not run"}
    session = await held(section_of({"turn": [step]}), prompted)
    assert session.spoken == ["rm is refused", "not run"]


async def test_an_agent_of_another_protocol_could_not_start() -> None:
    session = await held(section_of({"protocol": 2}), prompted)
    assert session.failures == [Category.COULD_NOT_START]


async def test_an_agent_that_cannot_be_launched_could_not_start() -> None:
    session = await held({"command": "/nonexistent/agent"}, prompted)
    assert session.failures == [Category.COULD_NOT_START]


@pytest.mark.parametrize("names", [("…",), ("my notes", "My-Notes")])
async def test_accepted_tools_that_cannot_each_have_their_server_could_not_start(names: tuple[str, ...]) -> None:
    servers = tuple(ToolServer(name=name, command="serve", args=()) for name in names)
    session = await held(section_of({}), prompted, accepted=AcceptedTools(servers=servers, commands=()))
    assert session.failures == [Category.COULD_NOT_START]


def test_a_thought_of_the_agent_is_not_said() -> None:
    thought = AgentThoughtChunk(content=TextContentBlock(text="hmm", type="text"), session_update="agent_thought_chunk")
    assert heard_of(thought, MORNING) is None


def test_a_chunk_that_is_not_text_says_nothing() -> None:
    image = ImageContentBlock(data="", mime_type="image/png", type="image")
    assert heard_of(AgentMessageChunk(content=image, session_update="agent_message_chunk"), MORNING) == Said(text="")


def test_the_text_of_a_tool_call_leaves_out_what_is_not_text() -> None:
    image = ImageContentBlock(data="", mime_type="image/png", type="image")
    progress = ToolCallProgress(
        tool_call_id="t1",
        status="completed",
        content=[
            ContentToolCallContent(content=TextContentBlock(text="Done.", type="text"), type="content"),
            ContentToolCallContent(content=image, type="content"),
        ],
        session_update="tool_call_update",
    )
    assert heard_of(progress, MORNING) == ToolChanged(
        tool_call_id="t1", title=None, status="completed", content="Done.", at=MORNING
    )


def test_a_request_whose_input_is_no_table_has_no_command() -> None:
    tool_call = ToolCallUpdate(tool_call_id="t1", kind="execute", raw_input="ls")
    options = [PermissionOption(option_id="no", name="No", kind="reject_once")]
    assert request_of(tool_call, options) == Request(
        title="", kind="execute", command=None, options=(Option(option_id="no", kind="reject_once"),)
    )
