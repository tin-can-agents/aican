from datetime import UTC, datetime

import anyio
import pytest
from aican_assistant import ports
from aican_kernel.events import Event

from aican.configuration.language import language_pack
from aican.configuration.settings import AssistantSettings
from aican.entrypoints.assistant import Asking, Spoken, bridge_of, unanswered_after_of, update_of
from aican.features.conversation.abilities.hold_conversation.domain.assistant import (
    AgentMessageChunk,
    ClipStopRequested,
    Prompt,
    SessionUpdate,
    ToolCall,
    ToolCallCompleted,
    ToolCallUpdate,
    TurnEnded,
    TurnStarted,
)
from aican.features.conversation.domain.board import Task
from aican.features.conversation.domain.turn_taking import Recording

pytestmark = pytest.mark.anyio

MORNING = datetime(2026, 11, 15, 9, 0, tzinfo=UTC)
NOTHING_ACCEPTED = ports.AcceptedTools(servers=(), commands=())


async def publish(_event: Event, /) -> None:
    await anyio.lowlevel.checkpoint()


@pytest.mark.parametrize(
    ("told", "heard"),
    [
        (
            ports.AgentMessageChunk(text="Hi.", recording=None, closing=True),
            AgentMessageChunk(text="Hi.", recording=None, closing=True),
        ),
        (
            ports.AgentMessageChunk(text="", recording=ports.Recording(name="a", path="/a"), closing=False),
            AgentMessageChunk(text="", recording=Recording(name="a", path="/a"), closing=False),
        ),
        (ports.ClipStopRequested(), ClipStopRequested()),
        (ports.TurnStarted(), TurnStarted()),
        (ports.TurnEnded(working=True, agents=None), TurnEnded(working=True, agents=None)),
        (
            ports.TurnEnded(working=False, agents=(ports.Task(id="a1", description="d", kind="k"),)),
            TurnEnded(working=False, agents=(Task(id="a1", description="d", kind="k"),)),
        ),
        (ports.ToolCall(tool_call_id="a1", title="Explore"), ToolCall(tool_call_id="a1", title="Explore")),
        (
            ports.ToolCallUpdate(tool_call_id="a1", title="Read", at=MORNING),
            ToolCallUpdate(tool_call_id="a1", title="Read", at=MORNING),
        ),
        (
            ports.ToolCallCompleted(tool_call_id="a1", content="Done.", agents=()),
            ToolCallCompleted(tool_call_id="a1", content="Done.", agents=()),
        ),
    ],
)
def test_what_the_assistant_tells_becomes_the_value_of_the_conversation(
    told: ports.Update, heard: SessionUpdate
) -> None:
    assert update_of(told) == heard


async def ready() -> bool:
    return True


async def checked(_path: str) -> None:
    await anyio.lowlevel.checkpoint()


async def until_ready() -> None:
    await anyio.lowlevel.checkpoint()


def board() -> str:
    return "{}"


async def heard_through_the_bridge(update: ports.Update) -> tuple[ports.Bridge, SessionUpdate]:
    heard_in, heard_out = anyio.create_memory_object_stream[SessionUpdate](1)
    asking = Asking(board=board, voice_ready=ready, until_voice_ready=until_ready, check_clip=checked)
    bridge = bridge_of(language_pack("en"), "/clips", asking, heard_in.send, NOTHING_ACCEPTED)
    async with heard_in, heard_out:
        await bridge.heard(update)
        return bridge, await heard_out.receive()


async def test_the_bridge_hands_what_it_hears_to_the_conversation() -> None:
    _, heard = await heard_through_the_bridge(ports.TurnStarted())
    assert heard == TurnStarted()


async def test_the_bridge_tells_where_the_clips_are_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert "/clips" in bridge.words.play_path


async def test_the_bridge_hands_the_refusal_of_a_tool_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.words.refused_tool == language_pack("en").refused_tool


async def test_the_bridge_hands_the_notice_of_a_new_session_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.words.new_session == language_pack("en").new_session


async def test_the_bridge_hands_the_reminder_of_a_text_left_unsaid_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.words.unsaid == language_pack("en").unsaid_reminder


async def test_the_bridge_hands_the_wait_for_the_voice() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.until_voice_ready is until_ready


async def test_the_bridge_hands_the_tools_accepted() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.accepted == NOTHING_ACCEPTED


class Listening:
    def __init__(self) -> None:
        self.said: list[object] = []

    async def prompt(self, prompt: ports.Prompt, /) -> None:
        self.said.append(prompt)

    async def tell(self, text: str, /) -> None:
        self.said.append(text)

    async def cancel(self) -> None:
        self.said.append("cancelled")

    async def close(self) -> None:
        self.said.append("closed")


async def test_the_conversation_speaks_to_the_assistant_through_its_port() -> None:
    listening = Listening()
    spoken = Spoken(assistant=listening)
    await spoken.prompt(Prompt(text="hi", interrupted=True, failure=None))
    await spoken.tell("news")
    await spoken.cancel()
    await spoken.close()
    assert listening.said == [
        ports.Prompt(text="hi", interrupted=True, failure=None),
        "news",
        "cancelled",
        "closed",
    ]


async def test_the_wait_of_a_reloaded_section_is_read_from_a_new_adapter() -> None:
    section = AssistantSettings.model_validate({"adapter": "acp", "acp": {"command": "agent", "unanswered_after": 4.0}})
    assert await unanswered_after_of(section, publish) == 4.0
