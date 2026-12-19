import io
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_assistant import ports
from aican_kernel.events import Event

from aican.configuration.language import language_pack
from aican.configuration.sections import load_settings
from aican.configuration.settings import AssistantSettings
from aican.entrypoints.command_line import aican
from aican.entrypoints.control.tools import Serving
from aican.entrypoints.conversation.assistant import (
    Asking,
    Line,
    Spoken,
    accepted_relays,
    accepted_tools,
    bridge_of,
    opened_assistant,
    unanswered_after_of,
    update_of,
)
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
    Unsaid,
)
from aican.features.conversation.domain.turn_taking import Recording
from aican.features.standby.domain.standby import AgentQuit, EndConfirmed, HungUp
from aican.features.standby.domain.standby import Event as StandbyEvent
from aican.libraries.console.invocation import Terminal

pytestmark = pytest.mark.anyio

MORNING = datetime(2026, 11, 15, 9, 0, tzinfo=UTC)
HELLO = Prompt(text="Hello.", interrupted=False, notes=())
PATIENCE = 5.0
NOTHING_ACCEPTED = ports.AcceptedTools(servers=(), commands=(), secrets=())
STOPWATCH: Final = """
from mcp.server.mcpserver import MCPServer

server = MCPServer("stopwatch")


@server.tool()
def start() -> str:
    return "started"


server.run()
"""
QUIET: Final = Terminal(incoming=io.StringIO(), outgoing=io.StringIO())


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
        (
            ports.Unsaid(said=4, written=150, ratio=3, floor=120, text="A long list."),
            Unsaid(said=4, written=150, ratio=3, floor=120, text="A long list."),
        ),
        (ports.TurnStarted(), TurnStarted()),
        (ports.TurnEnded(working=True), TurnEnded(working=True)),
        (ports.TurnEnded(working=False), TurnEnded(working=False)),
        (ports.ToolCall(tool_call_id="a1", title="Explore"), ToolCall(tool_call_id="a1", title="Explore")),
        (
            ports.ToolCallUpdate(tool_call_id="a1", title="Read", at=MORNING),
            ToolCallUpdate(tool_call_id="a1", title="Read", at=MORNING),
        ),
        (
            ports.ToolCallCompleted(tool_call_id="a1", content="Done."),
            ToolCallCompleted(tool_call_id="a1", content="Done."),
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


async def listened(asked: ports.Listen) -> ports.Listened:
    await anyio.lowlevel.checkpoint()
    return ports.Listened(text=asked.name, refused=False)


async def controlled(order: ports.ListeningOrder) -> ports.Listened:
    await anyio.lowlevel.checkpoint()
    return ports.Listened(text=order.value, refused=False)


def unkept(_output: ports.AgentOutput) -> None:
    return None


async def until_ready() -> None:
    await anyio.lowlevel.checkpoint()


def board() -> str:
    return "{}"


async def heard_through_the_bridge(update: ports.Update) -> tuple[ports.Bridge, SessionUpdate]:
    heard_in, heard_out = anyio.create_memory_object_stream[SessionUpdate](1)
    asking = Asking(
        board=board,
        voice_ready=ready,
        until_voice_ready=until_ready,
        check_clip=checked,
        listen=listened,
        control_listening=controlled,
        output=unkept,
    )
    bridge = bridge_of(language_pack("en"), "/clips", asking, heard_in.send, NOTHING_ACCEPTED)
    async with heard_in, heard_out:
        await bridge.heard(update)
        return bridge, await heard_out.receive()


async def test_the_bridge_hands_what_it_hears_to_the_conversation() -> None:
    _, heard = await heard_through_the_bridge(ports.TurnStarted())
    assert heard == TurnStarted()


async def test_the_bridge_hands_what_is_listened_to_over() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    asked = await bridge.listen(ports.Listen(name="Jazz", shuffled=None, repeat=None))
    ordered = await bridge.control_listening(ports.ListeningOrder.STOP)
    assert (asked.text, ordered.text) == ("Jazz", "stop")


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


async def test_the_bridge_hands_the_refusal_of_a_foreground_command_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.words.foreground == language_pack("en").foreground_refusal


async def test_the_bridge_hands_the_failure_of_a_prompt_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.words.failed_prompt == language_pack("en").failed_prompt


async def test_the_bridge_hands_the_compaction_of_the_agent_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.words.compacting == language_pack("en").compacting


async def test_the_bridge_hands_the_compaction_still_running_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.words.still_compacting == language_pack("en").still_compacting


async def test_the_bridge_hands_the_end_of_the_compaction_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.words.compacted == language_pack("en").compacted


async def test_the_bridge_hands_the_refusal_of_a_tool_used_before_speaking_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.words.unannounced == language_pack("en").unannounced_refusal


async def test_the_bridge_hands_the_action_of_a_shell_command_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.words.command_action == language_pack("en").command_action


async def test_the_bridge_hands_the_action_of_a_search_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.words.search_action == language_pack("en").search_action


async def test_the_bridge_hands_the_action_of_a_web_fetch_or_search_in_the_words_of_the_language() -> None:
    bridge, _ = await heard_through_the_bridge(ports.TurnStarted())
    assert bridge.words.web_action == language_pack("en").web_action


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
    await spoken.prompt(Prompt(text="hi", interrupted=True, notes=("Paused.",)))
    await spoken.tell("news")
    await spoken.cancel()
    await spoken.close()
    assert listening.said == [
        ports.Prompt(text="hi", notes=("Paused.",)),
        "news",
        "cancelled",
        "closed",
    ]


async def test_a_confirmed_end_closes_the_agent_through_its_port() -> None:
    listening = Listening()
    await Spoken(assistant=listening).end()
    assert listening.said == ["closed"]


async def test_the_wait_of_a_reloaded_section_is_read_from_a_new_adapter() -> None:
    section = AssistantSettings.model_validate({"adapter": "acp", "acp": {"command": "agent", "unanswered_after": 4.0}})
    assert await unanswered_after_of(section, publish) == 4.0


def acp_waiting(seconds: float) -> AssistantSettings:
    return AssistantSettings.model_validate(
        {"adapter": "acp", "acp": {"command": "agent", "unanswered_after": seconds}}
    )


@dataclass
class Held:
    settings: AssistantSettings


async def wait_read_after_a_reload() -> float:
    held = Held(settings=acp_waiting(4.0))
    async with opened_assistant(lambda: held.settings, publish) as peer:
        held.settings = acp_waiting(9.0)
        return peer.unanswered_after


async def test_the_assistant_reads_its_section_as_the_bridge_holds_it_now() -> None:
    assert await wait_read_after_a_reload() == 9.0


def configured_with_a_tool(home: Path) -> Path:
    server = home / "server.py"
    _ = server.write_text(STOPWATCH, encoding="utf-8")
    config = home / "config.toml"
    lines = (
        f'log_file = "{home / "aican.log"}"',
        "[transport]",
        'adapter = "mumble"',
        "[transport.mumble]",
        'host = "voice.example.org"',
        'password = "secret"',
        'server_certificate = "/etc/aican/server.pem"',
        "[assistant.acp]",
        'command = "claude-agent-acp"',
        "[command_sheets]",
        f'directory = "{home / "sheets"}"',
        "mcp = { timeout = 20.0 }",
        "[[tools]]",
        'alias = "chrono"',
        f'mcp = {{ command = "{sys.executable}", args = ["{server}"] }}',
    )
    _ = config.write_text("\n".join(lines), encoding="utf-8")
    aican.main(["--config", str(config), "tools", "allow", "chrono"], obj=QUIET, standalone_mode=False)
    return config


def serving(config: Path) -> Serving:
    return Serving(scripts=Path("/venv/bin"), config=config, sockets=config.with_name("sockets"))


def test_the_bridge_hands_its_assistant_the_accepted_servers_and_commands(tmp_path: Path) -> None:
    config = configured_with_a_tool(tmp_path)
    assert accepted_tools(load_settings(config), serving(config)) == ports.AcceptedTools(
        servers=(ports.ToolServer(name="chrono", command=sys.executable, args=(str(tmp_path / "server.py"),)),),
        commands=(),
        secrets=(),
    )


def test_the_bridge_tells_its_assistant_the_variables_that_hold_a_secret(tmp_path: Path) -> None:
    config = configured_with_a_tool(tmp_path)
    web = [
        "[[tools]]",
        'alias = "weather"',
        "[tools.openapi]",
        'description = "/weather.json"',
        'address = "https://api.example.org"',
        'operations = ["GET /forecast"]',
        'secret = { scheme = "Key", variable = "WEATHER_KEY" }',
    ]
    with config.open("a", encoding="utf-8") as file:
        _ = file.write("\n" + "\n".join(web))
    assert accepted_tools(load_settings(config), serving(config)).secrets == ("WEATHER_KEY",)


def test_a_tool_that_waits_is_not_served_through_the_bridge(tmp_path: Path) -> None:
    config = configured_with_a_tool(tmp_path)
    assert accepted_relays(load_settings(config), serving(config)) == ()


@dataclass(slots=True)
class FakeAssistant:
    done: list[str] = field(default_factory=list[str])

    async def prompt(self, prompt: Prompt, /) -> None:
        self.done.append(f"prompted {prompt.text}")

    async def tell(self, text: str, /) -> None:
        self.done.append(f"told {text}")

    async def cancel(self) -> None:
        self.done.append("cancelled")

    async def close(self) -> None:
        self.done.append("closed")

    async def end(self) -> None:
        self.done.append("ended")


@dataclass(slots=True)
class FakeRefusal:
    hoisted: bool = False

    def hoist(self) -> None:
        self.hoisted = True

    def lower(self) -> bool:
        lowered, self.hoisted = self.hoisted, False
        return lowered


async def everything(line: Line) -> None:
    await line.prompt(HELLO)
    await line.tell("News.")
    await line.cancel()
    await line.close()


def ignored(_event: StandbyEvent) -> None:
    return None


def taken_by(assistant: FakeAssistant, refusal: FakeRefusal) -> Line:
    line = Line(ignored)
    line.take(assistant, refusal)
    return line


async def test_the_agent_on_the_line_is_reached() -> None:
    assistant = FakeAssistant()
    await everything(taken_by(assistant, FakeRefusal()))
    assert assistant.done == ["prompted Hello.", "told News.", "cancelled", "closed"]


async def test_an_agent_gone_is_not_reached() -> None:
    assistant = FakeAssistant()
    line = taken_by(assistant, FakeRefusal())
    line.free()
    await everything(line)
    assert assistant.done == []


async def test_an_agent_that_was_closed_is_not_reached_again() -> None:
    assistant = FakeAssistant()
    line = taken_by(assistant, FakeRefusal())
    await line.close()
    await everything(line)
    assert assistant.done == ["closed"]


def test_a_stop_refuses_the_tools_of_the_agent_on_the_line() -> None:
    refusal = FakeRefusal()
    taken_by(FakeAssistant(), refusal).hoist()
    assert refusal.hoisted


def test_the_refusal_of_the_agent_on_the_line_is_lowered() -> None:
    assert taken_by(FakeAssistant(), FakeRefusal(hoisted=True)).lower()


def test_without_an_agent_there_is_no_refusal_to_lower() -> None:
    line = Line(ignored)
    line.hoist()
    assert not line.lower()


@dataclass(slots=True)
class Conversations:
    line: Line
    endings: list[Callable[[], Awaitable[None]]]
    held: int = 0

    async def __call__(self) -> None:
        ending = self.endings[self.held]
        self.held += 1
        await ending()


async def left() -> None:
    await anyio.lowlevel.checkpoint()


def said_goodbye_then_called(line: Line) -> Callable[[], Awaitable[None]]:
    async def ending() -> None:
        await line.close()
        line.call()

    return ending


def called_then_said_goodbye(line: Line) -> Callable[[], Awaitable[None]]:
    async def ending() -> None:
        line.call()
        await line.close()

    return ending


async def conversations_held(*endings: Callable[[Line], Callable[[], Awaitable[None]]]) -> int:
    line = Line(ignored)
    conversations = Conversations(line, [ending(line) for ending in endings])
    with anyio.move_on_after(0.1):
        await line.held(conversations)
    return conversations.held


def ended(_line: Line) -> Callable[[], Awaitable[None]]:
    return left


def lost_then_called(line: Line) -> Callable[[], Awaitable[None]]:
    async def ending() -> None:
        await anyio.lowlevel.checkpoint()
        line.lost()
        line.call()

    return ending


def called_then_lost(line: Line) -> Callable[[], Awaitable[None]]:
    async def ending() -> None:
        await anyio.lowlevel.checkpoint()
        line.call()
        line.lost()

    return ending


async def test_a_new_call_after_an_agent_that_could_not_start_starts_a_new_conversation() -> None:
    assert await conversations_held(lost_then_called, ended) == 2


async def test_without_a_new_call_after_an_agent_that_could_not_start_the_bridge_waits() -> None:
    assert await conversations_held(called_then_lost, ended) == 1


async def test_an_agent_that_could_not_start_tells_that_the_line_hangs_up_then_the_agent_quits() -> None:
    told: list[StandbyEvent] = []
    line = Line(told.append)
    with anyio.fail_after(PATIENCE):
        await line.held(Conversations(line, [lost_then_called(line), left]))
    assert told == [HungUp(), AgentQuit()]


async def test_a_new_call_after_a_goodbye_starts_a_new_conversation() -> None:
    assert await conversations_held(said_goodbye_then_called, ended) == 2


async def test_without_a_new_call_after_a_goodbye_the_bridge_waits() -> None:
    assert await conversations_held(called_then_said_goodbye, ended) == 1


async def test_the_bridge_ends_with_an_agent_that_stops_by_itself() -> None:
    line = Line(ignored)
    with anyio.fail_after(PATIENCE):
        await line.held(Conversations(line, [left]))
    assert not line.hung_up


async def test_the_bridge_ends_with_a_later_agent_that_stops_by_itself() -> None:
    line = Line(ignored)
    with anyio.fail_after(PATIENCE):
        await line.held(Conversations(line, [said_goodbye_then_called(line), left]))
    assert not line.hung_up


async def test_a_goodbye_tells_that_the_agent_hangs_up_then_quits() -> None:
    told: list[StandbyEvent] = []
    line = Line(told.append)
    with anyio.fail_after(PATIENCE):
        await line.held(Conversations(line, [said_goodbye_then_called(line), left]))
    assert told == [HungUp(), AgentQuit()]


async def test_a_confirmed_end_ends_the_agent_on_the_line() -> None:
    assistant = FakeAssistant()
    await taken_by(assistant, FakeRefusal()).end()
    assert assistant.done == ["ended"]


async def test_an_agent_whose_session_ended_is_not_reached_again() -> None:
    assistant = FakeAssistant()
    line = taken_by(assistant, FakeRefusal())
    await line.end()
    await everything(line)
    assert assistant.done == ["ended"]


async def test_a_confirmed_end_reaches_no_agent_gone() -> None:
    assistant = FakeAssistant()
    line = taken_by(assistant, FakeRefusal())
    line.free()
    await line.end()
    assert assistant.done == []


def confirmed_end_then_called(line: Line) -> Callable[[], Awaitable[None]]:
    async def ending() -> None:
        await line.end()
        line.call()

    return ending


async def test_a_confirmed_end_tells_that_the_session_ended_then_that_the_agent_quits() -> None:
    told: list[StandbyEvent] = []
    line = Line(told.append)
    with anyio.fail_after(PATIENCE):
        await line.held(Conversations(line, [confirmed_end_then_called(line), left]))
    assert told == [EndConfirmed(), AgentQuit()]
