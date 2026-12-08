import sys
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, ClassVar, Final, cast

import anyio
import pytest
from aican_assistant.ports import (
    AcceptedTools,
    AgentMessageChunk,
    AssistantAdapter,
    AssistantPeer,
    Bridge,
    Prompt,
    ToolCall,
    ToolCallCompleted,
    ToolServer,
    TurnEnded,
    TurnStarted,
    Words,
)
from aican_kernel.adapter import Context
from aican_kernel.events import Failed
from aican_kernel.problems import Category

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from aican_assistant.ports import Assistant, Update
    from aican_kernel.adapter import Section
    from aican_kernel.events import Event

BRICK: Final = "assistant"


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, AssistantAdapter) else ["the adapter does not fill the port"]


def unknown_live_keys(adapter: AssistantAdapter) -> list[str]:
    described = cast("Mapping[str, object]", adapter.schema.get("properties", {}))
    return [f"{key} applies on a reload and is not a setting" for key in sorted(adapter.reloadable - set(described))]


def misshapen(peer: object) -> list[str]:
    if not isinstance(peer, AssistantPeer):
        return ["what is opened does not fill the port"]
    return [] if peer.unanswered_after > 0 else ["the wait for an unanswering assistant is not positive"]


class AssistantConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_the_adapter_fills_its_port(self, assistant_adapter: AssistantAdapter) -> None:
        nothing_wrong(unfilled(assistant_adapter))

    def test_every_setting_of_the_adapter_has_a_description(self, assistant_adapter: AssistantAdapter) -> None:
        nothing_wrong(undescribed(assistant_adapter))

    def test_the_keys_applied_on_a_reload_are_settings(self, assistant_adapter: AssistantAdapter) -> None:
        nothing_wrong(unknown_live_keys(assistant_adapter))

    def test_the_settings_given_raise_no_problem(
        self, assistant_adapter: AssistantAdapter, assistant_section: Section
    ) -> None:
        nothing_wrong(problems(assistant_adapter, assistant_section))

    async def test_what_is_opened_has_the_shape_of_the_port(
        self, assistant_adapter: AssistantAdapter, assistant_section: Section
    ) -> None:
        async with assistant_adapter.opened(assistant_section, context(BRICK)) as peer:
            nothing_wrong(misshapen(peer))


REPLY: Final = "Here is the answer you asked for."
GRANTED: Final = "The tool ran."
REFUSED: Final = "The tool was refused."
ACCEPTED_SERVER: Final = "notes"
ACCEPTED_COMMAND: Final = "ls"
WAIT: Final = 30.0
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
)
ACCEPTED: Final = AcceptedTools(
    servers=(ToolServer(name=ACCEPTED_SERVER, command=sys.executable, args=("-c", "pass")),),
    commands=(ACCEPTED_COMMAND,),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Replying:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class CallingATool:
    tool_call_id: str
    title: str
    content: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AskingForACommand:
    command: str
    granted: str
    refused: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AskingForAServerTool:
    server: str
    tool: str
    granted: str
    refused: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Crashing:
    pass


type Scenario = Replying | CallingATool | AskingForACommand | AskingForAServerTool | Crashing
type Scripted = Callable[[Scenario], Section]


def refused(tool: str) -> str:
    return WORDS.refused_tool.replace("{tool}", tool)


@dataclass(slots=True, kw_only=True)
class Session:
    updates: list[Update] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    ended: anyio.Event = field(default_factory=anyio.Event)

    async def heard(self, update: Update) -> None:
        self.updates.append(update)
        if isinstance(update, TurnEnded):
            self.ended.set()

    async def publish(self, event: Event, /) -> None:
        self.events.append(event)
        await anyio.lowlevel.checkpoint()

    @property
    def spoken(self) -> list[str]:
        return [update.text for update in self.updates if isinstance(update, AgentMessageChunk)]

    @property
    def failures(self) -> list[Category]:
        return [event.problem.category for event in self.events if isinstance(event, Failed)]


def _board() -> str:
    return "{}"


async def _ready() -> bool:
    return True


async def _checked(_path: str) -> None:
    await anyio.lowlevel.checkpoint()


def bridge_of(session: Session) -> Bridge:
    return Bridge(
        words=WORDS,
        version="0.0.0",
        heard=session.heard,
        board=_board,
        voice_ready=_ready,
        check_clip=_checked,
        accepted=ACCEPTED,
    )


async def _until_closed(session: Session, assistant: Assistant) -> None:
    await assistant.prompt(Prompt(text="Hello.", interrupted=False, acknowledgement=None, failure=None))
    await session.ended.wait()
    await assistant.close()


async def _forever(_session: Session, assistant: Assistant) -> None:
    await assistant.prompt(Prompt(text="Hello.", interrupted=False, acknowledgement=None, failure=None))
    await anyio.sleep_forever()


async def held(
    adapter: AssistantAdapter, section: Section, *, stopped: bool = False, crashing: bool = False
) -> Session:
    session = Session()
    talk = _forever if crashing else _until_closed
    async with adapter.opened(section, Context(brick=BRICK, clock=time.monotonic, publish=session.publish)) as peer:
        if stopped:
            peer.tool_refusal.hoist()

        async def converse(assistant: Assistant) -> None:
            await talk(session, assistant)

        with anyio.fail_after(WAIT):
            await peer.serve(bridge_of(session), converse)
    return session


def turn_unframed(session: Session) -> list[str]:
    framed = bool(session.updates) and isinstance(session.updates[0], TurnStarted)
    closed = bool(session.updates) and isinstance(session.updates[-1], TurnEnded)
    return [] if framed and closed else ["the turn is not told between its start and its end"]


def unsaid(session: Session, expected: list[str]) -> list[str]:
    return [] if session.spoken == expected else [f"said {session.spoken!r} instead of {expected!r}"]


def unrefused(session: Session) -> list[str]:
    told = session.spoken[1:] == [REFUSED]
    return [] if told else [f"said {session.spoken!r} instead of a refusal, then {REFUSED!r}"]


def untold_tool(session: Session, scenario: CallingATool) -> list[str]:
    called = ToolCall(tool_call_id=scenario.tool_call_id, title=scenario.title) in session.updates
    completed = [
        update.content
        for update in session.updates
        if isinstance(update, ToolCallCompleted) and update.tool_call_id == scenario.tool_call_id
    ]
    told = called and completed == [scenario.content]
    return [] if told else ["the tool call is not told with its title, then completed with its content"]


def unfailed(session: Session) -> list[str]:
    stopped = session.failures == [Category.STOPPED_WHILE_RUNNING]
    return [] if stopped else [f"the end of the assistant is told as {session.failures!r}"]


def failed(session: Session) -> list[str]:
    return [f"a closed session is told as failed: {session.failures!r}"] if session.failures else []


class AssistantSessionConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    async def test_a_prompt_gets_its_reply_within_its_turn(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        session = await held(assistant_adapter, assistant_scripted(Replying(text=REPLY)))
        nothing_wrong([*turn_unframed(session), *unsaid(session, [REPLY])])

    async def test_a_tool_call_is_told_then_completed(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = CallingATool(tool_call_id="call-1", title="Read the notes", content="Three notes.")
        nothing_wrong(untold_tool(await held(assistant_adapter, assistant_scripted(scenario)), scenario))

    async def test_an_accepted_command_is_granted(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = AskingForACommand(command=f"{ACCEPTED_COMMAND} -l notes", granted=GRANTED, refused=REFUSED)
        nothing_wrong(unsaid(await held(assistant_adapter, assistant_scripted(scenario)), [GRANTED]))

    async def test_a_tool_of_an_accepted_server_is_granted(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = AskingForAServerTool(server=ACCEPTED_SERVER, tool="search", granted=GRANTED, refused=REFUSED)
        nothing_wrong(unsaid(await held(assistant_adapter, assistant_scripted(scenario)), [GRANTED]))

    async def test_a_command_not_accepted_is_refused_and_the_refusal_is_told(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = AskingForACommand(command="rm -r notes", granted=GRANTED, refused=REFUSED)
        nothing_wrong(unsaid(await held(assistant_adapter, assistant_scripted(scenario)), [refused("rm"), REFUSED]))

    async def test_an_accepted_command_joined_to_another_by_the_shell_is_refused(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = AskingForACommand(command=f"{ACCEPTED_COMMAND} && rm -r notes", granted=GRANTED, refused=REFUSED)
        nothing_wrong(
            unsaid(await held(assistant_adapter, assistant_scripted(scenario)), [refused(ACCEPTED_COMMAND), REFUSED])
        )

    async def test_a_tool_of_a_server_not_accepted_is_refused_and_the_refusal_is_told(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = AskingForAServerTool(server="mail", tool="send", granted=GRANTED, refused=REFUSED)
        nothing_wrong(unrefused(await held(assistant_adapter, assistant_scripted(scenario))))

    async def test_after_a_stop_an_accepted_tool_is_refused_without_a_word(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = AskingForACommand(command=ACCEPTED_COMMAND, granted=GRANTED, refused=REFUSED)
        nothing_wrong(unsaid(await held(assistant_adapter, assistant_scripted(scenario), stopped=True), [REFUSED]))

    async def test_a_closed_session_ends_without_a_failure(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        nothing_wrong(failed(await held(assistant_adapter, assistant_scripted(Replying(text=REPLY)))))

    async def test_an_assistant_that_dies_ends_the_session_as_stopped_while_running(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        nothing_wrong(unfailed(await held(assistant_adapter, assistant_scripted(Crashing()), crashing=True)))
