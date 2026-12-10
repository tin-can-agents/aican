import io
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_assistant.ports import AcceptedTools, Assistant, AssistantPeer, Bridge, Converse, Prompt, Update, Words
from aican_assistant_claude_code.adapter import ClaudeCodeAssistantAdapter, ClaudeCodePeer
from aican_assistant_claude_code.engine import instructions_of, tools_of
from aican_assistant_claude_code.engine import served as serving
from aican_assistant_claude_code.settings import ClaudeCodeSettings
from aican_kernel.adapter import Section
from aican_testing.assistant_conformance import AssistantConformance
from aican_testing.conformance import context

pytestmark = pytest.mark.anyio

HANDSHAKE: Final = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "claude", "version": "0"}},
}
WORDS: Final = Words(
    instructions="Answer with reply.",
    reply="Speak a reply",
    reply_text="The text",
    end_session="Say goodbye",
    end_session_text="The goodbye",
    board="Read the board",
    play="Play a file",
    play_path="The path",
    play_label="The label",
    stop_clip="Stop the clip",
    refused_tool="{tool} is refused",
    new_session="A new conversation starts.",
    unsaid="Say it with reply.",
)


class TestClaudeCodeConforms(AssistantConformance):
    @pytest.fixture
    def assistant_adapter(self) -> ClaudeCodeAssistantAdapter:
        return ClaudeCodeAssistantAdapter()

    @pytest.fixture
    def assistant_section(self) -> Section:
        return {}


async def heard(_update: Update) -> None:
    await anyio.lowlevel.checkpoint()


async def ready() -> bool:
    return True


async def checked(_path: str) -> None:
    await anyio.lowlevel.checkpoint()


async def until_ready() -> None:
    await anyio.lowlevel.checkpoint()


def board() -> str:
    return "{}"


BRIDGE: Final = Bridge(
    words=WORDS,
    version="9.9.9",
    heard=heard,
    board=board,
    voice_ready=ready,
    until_voice_ready=until_ready,
    check_clip=checked,
    accepted=AcceptedTools(servers=(), commands=()),
)


async def opened(section: Section) -> AssistantPeer:
    async with ClaudeCodeAssistantAdapter().opened(section, context("assistant")) as peer:
        return peer


def problems(section: Section) -> list[str | None]:
    return [problem.detail for problem in ClaudeCodeAssistantAdapter().problems(section)]


def test_a_bad_setting_is_a_problem_named_after_its_key() -> None:
    assert problems({"unanswered_after": 0.0, "mystery": 1}) == ["unanswered_after", "mystery"]


def test_only_the_wait_for_an_unanswering_claude_code_applies_on_a_reload() -> None:
    assert ClaudeCodeAssistantAdapter().reloadable == {"unanswered_after"}


def test_the_adapter_can_run() -> None:
    assert ClaudeCodeAssistantAdapter().available()


async def test_the_wait_for_claude_code_to_answer_comes_from_the_section() -> None:
    assert (await opened({"unanswered_after": 4.0})).unanswered_after == 4.0


async def test_the_run_is_described_by_the_models_of_claude_code() -> None:
    assert (await opened({"model": "sonnet", "subagent_model": "claude-opus-5-5"})).attributes == {
        "aican.claude.model": "sonnet",
        "aican.claude.subagent_model": "claude-opus-5-5",
    }


async def test_a_run_on_claude_codes_own_models_names_them_default() -> None:
    assert (await opened({})).attributes == {
        "aican.claude.model": "default",
        "aican.claude.subagent_model": "default",
    }


async def test_a_stop_refuses_the_tools_through_the_stop_flag(tmp_path: Path) -> None:
    (await opened({"stop_flag": str(tmp_path / "stop")})).tool_refusal.hoist()
    assert (tmp_path / "stop").exists()


def test_instructions_come_from_the_user_file_when_it_exists(tmp_path: Path) -> None:
    path = tmp_path / "instructions.md"
    _ = path.write_text("  Speak like a pirate.\n", encoding="utf-8")
    assert instructions_of(path, default="Be brief.") == "Speak like a pirate."


def test_instructions_fall_back_to_the_default_without_a_user_file(tmp_path: Path) -> None:
    assert instructions_of(tmp_path / "absent.md", default="Be brief.") == "Be brief."


def test_the_tools_of_the_channel_take_the_words_and_the_calls_of_the_bridge() -> None:
    tools = tools_of(BRIDGE)
    assert (tools.reply.description, tools.board.read, tools.play.path_description) == (
        "Speak a reply",
        board,
        "The path",
    )


async def prompting(assistant: Assistant) -> None:
    await assistant.prompt(Prompt(text="hello", interrupted=False, acknowledgement=None, failure=None))


def served_settings(tmp_path: Path) -> ClaudeCodeSettings:
    return ClaudeCodeSettings(
        activity_socket=tmp_path / "activity.sock", instructions_file=tmp_path / "absent.md", claude_pid=None
    )


async def served(tmp_path: Path, request: Mapping[str, object], converse: Converse = prompting) -> str:
    written = io.StringIO()
    peer = ClaudeCodePeer(
        settings=served_settings(tmp_path),
        served=serving,
        stdin=anyio.wrap_file(io.StringIO(f"{json.dumps(request)}\n")),
        stdout=anyio.wrap_file(written),
    )
    await peer.serve(BRIDGE, converse)
    return written.getvalue()


async def test_serving_answers_claude_code_with_the_instructions_and_the_version(tmp_path: Path) -> None:
    written = await served(tmp_path, HANDSHAKE)
    assert ("Answer with reply." in written, "9.9.9" in written) == (True, True)


async def test_serving_hands_the_assistant_to_the_conversation(tmp_path: Path) -> None:
    assert "notifications/claude/channel" in await served(tmp_path, HANDSHAKE)


async def listening_while_conversing(tmp_path: Path) -> bool:
    socket = anyio.Path(tmp_path / "activity.sock")
    reading, writing = os.pipe()
    conversed = anyio.Event()

    async def converse(_assistant: Assistant) -> None:
        with anyio.fail_after(5):
            while not await socket.is_socket():
                await anyio.lowlevel.checkpoint()
        conversed.set()
        os.close(writing)

    with os.fdopen(reading, encoding="utf-8") as stdin:
        peer = ClaudeCodePeer(
            settings=served_settings(tmp_path),
            served=serving,
            stdin=anyio.wrap_file(stdin),
            stdout=anyio.wrap_file(io.StringIO()),
        )
        await peer.serve(BRIDGE, converse)
    return conversed.is_set()


async def test_serving_listens_to_the_hooks_while_the_conversation_runs(tmp_path: Path) -> None:
    assert await listening_while_conversing(tmp_path)


def test_the_stop_clip_tool_takes_its_description_from_the_bridge() -> None:
    assert tools_of(BRIDGE).stop_clip.description == "Stop the clip"
