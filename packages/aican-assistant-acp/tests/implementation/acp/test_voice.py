from dataclasses import replace
from typing import Final, cast

import pytest
from acp.schema import McpError, McpErrorResponse, McpResultResponse
from aican_assistant.ports import AgentMessageChunk, Bridge
from aican_assistant_acp.implementation.acp.engine import mcp_response
from aican_assistant_acp.implementation.acp.voice import (
    VOICE_UNAVAILABLE,
    Failure,
    Voice,
    called,
    ignored_notification,
    refused_request,
    relayed,
    tools_of,
    voice_server,
)
from aican_testing.acp_agent import MCP_ENVELOPE
from aican_testing.assistant_conformance import WORDS, Session, bridge_of
from mcp.shared.exceptions import MCPError

pytestmark = pytest.mark.anyio

HINT: Final = {"anthropic/alwaysLoad": True}


class Heard:
    def __init__(self) -> None:
        self.chunks: list[AgentMessageChunk] = []

    async def spoke(self, chunk: AgentMessageChunk) -> None:
        self.chunks.append(chunk)


async def refusing(path: str) -> None:
    message = f"{path} is not in a folder of clips"
    raise ValueError(message)


async def silent() -> bool:
    return False


def announced() -> bool:
    return False


def unannounced() -> bool:
    return True


def voice_of(bridge: Bridge, heard: Heard) -> Voice:
    return Voice(bridge=bridge, spoke=heard.spoke, meta=HINT, unannounced=announced)


async def text_of(name: str, arguments: dict[str, object], bridge: Bridge | None = None) -> tuple[str, bool]:
    result = await called(voice_of(bridge or bridge_of(Session()), Heard()), name, arguments)
    return " ".join(block.text for block in result.content if block.type == "text"), bool(result.is_error)


def test_every_tool_of_the_bridge_carries_the_hints_of_the_settings() -> None:
    assert {tool.name: tool.meta for tool in tools_of(WORDS, HINT)} == {
        "reply": HINT,
        "end_session": HINT,
        "board": HINT,
        "play": HINT,
        "stop_clip": HINT,
        "listen": HINT,
        "control_listening": HINT,
    }


async def test_a_reply_without_text_is_refused() -> None:
    _, refused = await text_of("reply", {})
    assert refused


async def test_a_goodbye_without_text_is_refused() -> None:
    _, refused = await text_of("end_session", {"text": 3})
    assert refused


async def test_a_reply_while_the_voice_does_not_answer_tells_the_agent_to_send_it_again() -> None:
    assert await text_of("reply", {"text": "Hi."}, replace(bridge_of(Session()), voice_ready=silent)) == (
        VOICE_UNAVAILABLE,
        True,
    )


async def test_a_clip_the_bridge_refuses_is_refused_with_its_reason() -> None:
    bridge = replace(bridge_of(Session()), check_clip=refusing)
    assert await text_of("play", {"path": "/etc/passwd"}, bridge) == ("/etc/passwd is not in a folder of clips", True)


async def test_what_the_user_names_is_listened_to() -> None:
    assert await text_of("listen", {"name": "Jazz", "shuffled": True}) == ("listening to Jazz", False)


async def test_a_listening_the_bridge_refuses_is_refused_with_its_reason() -> None:
    assert await text_of("listen", {}) == ("listening to ", True)


async def test_a_listening_asked_wrongly_is_refused() -> None:
    _, refused = await text_of("listen", {"name": 3})
    assert refused


async def test_what_is_listened_to_is_controlled() -> None:
    assert await text_of("control_listening", {"order": "in_order"}) == ("in_order", False)


async def test_an_order_the_bridge_does_not_know_is_refused() -> None:
    _, refused = await text_of("control_listening", {"order": "dance"})
    assert refused


async def test_an_unknown_tool_is_refused() -> None:
    assert await text_of("dance", {}) == ("unknown tool: dance", True)


async def test_a_goodbye_ends_the_session_once_said() -> None:
    heard = Heard()
    _ = await called(voice_of(bridge_of(Session()), heard), "end_session", {"text": "Bye."})
    assert heard.chunks == [AgentMessageChunk(text="Bye.", recording=None, closing=True)]


async def test_the_agent_lists_the_tools_of_the_bridge() -> None:
    async with relayed(voice_server(voice_of(bridge_of(Session()), Heard()), "voice")) as relay:
        listed = await relay("tools/list", {"_meta": MCP_ENVELOPE})
    tools = cast("list[dict[str, object]]", cast("dict[str, object]", listed)["tools"])
    assert [tool["name"] for tool in tools] == [
        "reply",
        "end_session",
        "board",
        "play",
        "stop_clip",
        "listen",
        "control_listening",
    ]


async def test_a_method_the_bridge_does_not_serve_is_an_mcp_error() -> None:
    async with relayed(voice_server(voice_of(bridge_of(Session()), Heard()), "voice")) as relay:
        answered = await relay("prompts/list", {"_meta": MCP_ENVELOPE})
    assert answered == Failure(code=-32601, message="Method not found", data="prompts/list")


def test_an_mcp_error_reaches_the_agent_as_an_mcp_error() -> None:
    answered = mcp_response(Failure(code=-32601, message="Method not found", data="x"))
    assert answered == McpErrorResponse(error=McpError(code=-32601, message="Method not found", data="x"))


def test_an_mcp_result_reaches_the_agent_as_a_result() -> None:
    assert mcp_response({"tools": []}) == McpResultResponse(result={"tools": []})


async def test_the_bridge_sends_the_agent_no_request() -> None:
    with pytest.raises(MCPError):
        _ = await refused_request(None, "sampling/createMessage", None)


async def test_a_notification_of_the_agent_changes_nothing() -> None:
    assert await ignored_notification(None, "notifications/cancelled", None) is None


async def test_a_tool_of_the_bridge_called_before_the_agent_speaks_is_refused_with_the_reason() -> None:
    voice = replace(voice_of(bridge_of(Session()), Heard()), unannounced=unannounced)
    result = await called(voice, "board", {})
    assert [block.text for block in result.content if block.type == "text"] == [WORDS.unannounced]


async def test_a_reply_before_the_agent_has_spoken_is_said() -> None:
    heard = Heard()
    voice = replace(voice_of(bridge_of(Session()), heard), unannounced=unannounced)
    _ = await called(voice, "reply", {"text": "Let me look."})
    assert heard.chunks == [AgentMessageChunk(text="Let me look.", recording=None, closing=False)]
