import sys
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, ClassVar, Final, assert_never, cast

import anyio
import pytest
from aican_assistant.ports import (
    AcceptedTools,
    AgentMessageChunk,
    AssistantAdapter,
    AssistantPeer,
    Bridge,
    ClipStopRequested,
    Listen,
    Listened,
    ListeningOrder,
    Prompt,
    Recording,
    ToolCall,
    ToolCallCompleted,
    ToolCallUpdate,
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
    from collections.abc import Awaitable, Callable, Mapping

    from aican_assistant.ports import AgentOutput, Assistant, Update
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
        async with assistant_adapter.opened(assistant_section, context(BRICK, assistant_section)) as peer:
            nothing_wrong(misshapen(peer))


REPLY: Final = "Here is the answer you asked for."
ANNOUNCEMENT: Final = "Let me look."
GRANTED: Final = "The tool ran."
REFUSED: Final = "The tool was refused."
HISTORY: Final = "We spoke of the garden."
REMEMBERED: Final = "As we said, the garden."
FRESH: Final = "Nice to meet you."
ACCEPTED_SERVER: Final = "notes"
ACCEPTED_COMMAND: Final = "ls"
BOARD: Final = "Nobody is at work."
QUESTION: Final = "How many prompts?"
RUNNING: Final = "running"
CANCELLED: Final = "cancelled"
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
    listen="Listen to music",
    listen_name="The name",
    control_listening="Control what is listened to",
    refused_tool="{tool} is refused",
    new_session="A new conversation starts.",
    failed_prompt="The agent could not answer.",
    compacting="One moment.",
    still_compacting="Still a moment.",
    compacted="I am back.",
    unsaid="Say it with reply.",
    unreported="Say the result with reply.",
    foreground="Hand it out within {seconds} s.",
    unannounced="Speak first, then use your tools.",
    command_action="runs a command",
    search_action="searches the files",
    web_action="browses the web",
)
ACCEPTED: Final = AcceptedTools(
    servers=(ToolServer(name=ACCEPTED_SERVER, command=sys.executable, args=("-c", "pass")),),
    commands=(ACCEPTED_COMMAND,),
    secrets=(),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Replying:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Writing:
    text: str
    question: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SayingGoodbye:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadingTheBoard:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadingTheInstructions:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayingAClip:
    path: str
    label: str


@dataclass(frozen=True, slots=True, kw_only=True)
class StoppingTheClip:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class ListeningTo:
    name: str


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
class AskingBeforeSpeaking:
    command: str
    granted: str
    refused: str
    announcement: str


@dataclass(frozen=True, slots=True, kw_only=True)
class CallingBeforeSpeaking:
    tool_call_id: str
    title: str
    content: str
    announcement: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadingTheBoardBeforeSpeaking:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Crashing:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Cancelling:
    command: str
    granted: str
    refused: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RunningASubagent:
    session_id: str
    title: str
    action: str
    message: str
    background: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Remembering:
    history: str
    remembered: str
    fresh: str
    resumes: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Forgetting:
    remembered: str
    fresh: str


type Scenario = (
    Replying
    | Writing
    | SayingGoodbye
    | ReadingTheBoard
    | ReadingTheInstructions
    | PlayingAClip
    | StoppingTheClip
    | ListeningTo
    | CallingATool
    | AskingForACommand
    | AskingForAServerTool
    | AskingBeforeSpeaking
    | CallingBeforeSpeaking
    | ReadingTheBoardBeforeSpeaking
    | Crashing
    | Cancelling
    | RunningASubagent
    | Remembering
    | Forgetting
)
type Scripted = Callable[[Scenario], Section]


def refused(tool: str) -> str:
    return WORDS.refused_tool.replace("{tool}", tool)


@dataclass(slots=True, kw_only=True)
class Session:
    updates: list[Update] = field(default_factory=list)
    outputs: list[AgentOutput] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    ended: anyio.Event = field(default_factory=anyio.Event)
    ended_again: anyio.Event = field(default_factory=anyio.Event)
    completed: anyio.Event = field(default_factory=anyio.Event)

    async def heard(self, update: Update) -> None:
        self.updates.append(update)
        if isinstance(update, TurnEnded):
            (self.ended_again if self.ended.is_set() else self.ended).set()
        if isinstance(update, ToolCallCompleted):
            self.completed.set()

    async def publish(self, event: Event, /) -> None:
        self.events.append(event)
        await anyio.lowlevel.checkpoint()

    @property
    def said(self) -> list[str]:
        return [update.text for update in self.updates if isinstance(update, AgentMessageChunk)]

    @property
    def spoken(self) -> list[str]:
        return [text for text in self.said if text != WORDS.new_session]

    @property
    def told(self) -> list[Update]:
        notice = AgentMessageChunk(text=WORDS.new_session, recording=None, closing=False)
        return [update for update in self.updates if update != notice]

    @property
    def notices(self) -> int:
        return self.said.count(WORDS.new_session)

    @property
    def failures(self) -> list[Category]:
        return [event.problem.category for event in self.events if isinstance(event, Failed)]


def _board() -> str:
    return BOARD


async def _ready() -> bool:
    return True


async def _checked(_path: str) -> None:
    await anyio.lowlevel.checkpoint()


async def _listened(asked: Listen) -> Listened:
    await anyio.lowlevel.checkpoint()
    return Listened(text=f"listening to {asked.name}", refused=not asked.name)


async def _controlled(order: ListeningOrder) -> Listened:
    await anyio.lowlevel.checkpoint()
    return Listened(text=order.value, refused=False)


async def _until_ready() -> None:
    await anyio.lowlevel.checkpoint()


def bridge_of(session: Session) -> Bridge:
    return Bridge(
        words=WORDS,
        version="0.0.0",
        heard=session.heard,
        output=session.outputs.append,
        board=_board,
        voice_ready=_ready,
        until_voice_ready=_until_ready,
        check_clip=_checked,
        listen=_listened,
        control_listening=_controlled,
        accepted=ACCEPTED,
    )


async def _until_closed(session: Session, assistant: Assistant) -> None:
    await assistant.prompt(Prompt(text="Hello.", notes=()))
    await session.ended.wait()
    await assistant.close()


async def _until_left(session: Session, assistant: Assistant) -> None:
    await assistant.prompt(Prompt(text="Hello.", notes=()))
    await session.ended.wait()


async def _until_completed(session: Session, assistant: Assistant) -> None:
    await assistant.prompt(Prompt(text="Hello.", notes=()))
    await session.ended.wait()
    await session.completed.wait()
    await assistant.close()


async def _asked_again(session: Session, assistant: Assistant) -> None:
    await assistant.prompt(Prompt(text="Hello.", notes=()))
    await session.ended.wait()
    await assistant.prompt(Prompt(text=QUESTION, notes=()))
    await session.ended_again.wait()
    await assistant.close()


async def _cancelled_then_asked_again(session: Session, assistant: Assistant) -> None:
    await assistant.prompt(Prompt(text="Hello.", notes=()))
    await session.ended.wait()
    await assistant.cancel()
    await assistant.prompt(Prompt(text=QUESTION, notes=()))
    await session.ended_again.wait()
    await assistant.close()


async def _forever(_session: Session, assistant: Assistant) -> None:
    await assistant.prompt(Prompt(text="Hello.", notes=()))
    await anyio.sleep_forever()


type Talk = Callable[[Session, Assistant], Awaitable[None]]


async def held(
    adapter: AssistantAdapter, section: Section, *, stopped: bool = False, talk: Talk = _until_closed
) -> Session:
    session = Session()
    async with adapter.opened(
        section, Context(brick=BRICK, clock=time.monotonic, publish=session.publish, section=lambda: section)
    ) as peer:
        if stopped:
            peer.tool_refusal.hoist()

        async def converse(assistant: Assistant) -> None:
            await talk(session, assistant)

        with anyio.fail_after(WAIT):
            await peer.serve(bridge_of(session), converse)
    return session


def turn_unframed(session: Session) -> list[str]:
    told = session.told
    framed = bool(told) and isinstance(told[0], TurnStarted)
    closed = bool(told) and isinstance(told[-1], TurnEnded)
    return [] if framed and closed else ["the turn is not told between its start and its end"]


def unsaid(session: Session, expected: list[str]) -> list[str]:
    return [] if session.spoken == expected else [f"said {session.spoken!r} instead of {expected!r}"]


def prompted(session: Session, expected: int) -> list[str]:
    counted = session.spoken
    return [] if counted == [str(expected)] else [f"the agent counted {counted!r} prompts instead of {expected}"]


def unended(session: Session, goodbye: str) -> list[str]:
    closing = AgentMessageChunk(text=goodbye, recording=None, closing=True)
    return [] if closing in session.updates else [f"the goodbye {goodbye!r} does not end the session"]


def unplayed(session: Session, scenario: PlayingAClip) -> list[str]:
    name = scenario.path.rsplit("/", 1)[-1]
    clip = AgentMessageChunk(text=scenario.label, recording=Recording(name=name, path=scenario.path), closing=False)
    return [] if clip in session.updates else [f"the clip {scenario.path} is not played"]


def unstopped(session: Session) -> list[str]:
    return [] if ClipStopRequested() in session.updates else ["the clip is not stopped"]


def unrefused(session: Session) -> list[str]:
    told = [*session.spoken[:1], *session.spoken[2:]] == [ANNOUNCEMENT, REFUSED]
    return [] if told else [f"said {session.spoken!r} instead of {ANNOUNCEMENT!r}, a refusal, then {REFUSED!r}"]


def turns_told(session: Session) -> list[str]:
    framing = [type(update) for update in session.told if isinstance(update, TurnStarted | TurnEnded)]
    return [] if framing == [TurnStarted, TurnEnded] else [f"the turn is told as {framing!r} instead of once"]


type _AgentUpdate = ToolCall | ToolCallUpdate | ToolCallCompleted


def _of_agent(session: Session, agent_id: str) -> list[_AgentUpdate]:
    return [
        update
        for update in session.updates
        if isinstance(update, ToolCall | ToolCallUpdate | ToolCallCompleted) and update.tool_call_id == agent_id
    ]


def told_as_an_agent(session: Session, scenario: CallingATool) -> list[str]:
    told = _of_agent(session, scenario.tool_call_id)
    return [f"the assistant's own tool call is told as an agent: {told!r}"] if told else []


def _board_line(update: _AgentUpdate) -> tuple[str, str]:
    match update:
        case ToolCall(title=title):
            return ("started", title)
        case ToolCallUpdate(title=title):
            return ("acted", title)
        case ToolCallCompleted(content=content):
            return ("completed", content)
        case _:
            assert_never(update)


def untold_subagent(session: Session, scenario: RunningASubagent) -> list[str]:
    told = [_board_line(update) for update in _of_agent(session, scenario.session_id)]
    expected = [("started", scenario.title), ("acted", scenario.action), ("completed", scenario.message)]
    return [] if told == expected else [f"the subagent is told as {told!r} instead of {expected!r}"]


def told_within_the_turn(session: Session, scenario: RunningASubagent) -> list[str]:
    kinds = [type(update) for update in session.updates if not isinstance(update, AgentMessageChunk)]
    late = TurnEnded in kinds and ToolCallCompleted in kinds and kinds.index(ToolCallCompleted) > kinds.index(TurnEnded)
    return [] if late else [f"the end of the background subagent {scenario.session_id} is not told after the turn"]


def unnoticed(session: Session, expected: int) -> list[str]:
    noticed = session.notices
    return [] if noticed == expected else [f"a new session is told {noticed} times instead of {expected}"]


def told_from_the_history(session: Session) -> list[str]:
    started = [update for update in session.updates if isinstance(update, ToolCall)]
    return [f"the history put agents on the board: {started!r}"] if started else []


def unremembered(session: Session) -> list[str]:
    return [*unsaid(session, [REMEMBERED]), *unnoticed(session, 0), *told_from_the_history(session)]


async def restarted(adapter: AssistantAdapter, section: Section, *, talk: Talk = _until_left) -> Session:
    _ = await held(adapter, section, talk=talk)
    return await held(adapter, section)


def unfailed(session: Session) -> list[str]:
    stopped = session.failures == [Category.STOPPED_WHILE_RUNNING]
    return [] if stopped else [f"the end of the assistant is told as {session.failures!r}"]


def written(session: Session, kind: str) -> str:
    told = [cast("Mapping[str, object]", output.params.get("update", {})) for output in session.outputs]
    contents = [cast("Mapping[str, str]", update["content"]) for update in told if update.get("sessionUpdate") == kind]
    return "".join(content["text"] for content in contents)


def kinds_output(session: Session) -> list[str]:
    told = [
        cast("Mapping[str, str]", output.params.get("update", {})).get("sessionUpdate", "")
        for output in session.outputs
    ]
    return list(dict.fromkeys(told))


def unwritten(session: Session, text: str) -> list[str]:
    expected = {"user_message_chunk": "Hello.", "agent_message_chunk": text}
    wrong = [
        f"the output of {kind} is {written(session, kind)!r} instead of one starting with {start!r}"
        for kind, start in expected.items()
        if not written(session, kind).startswith(start)
    ]
    unordered = kinds_output(session)[:2] != list(expected)
    return [*wrong, *["the output is not told in order"] * unordered]


def conversations_output(session: Session) -> list[str]:
    told = len({output.conversation for output in session.outputs})
    return [] if told == 1 else [f"the output is told in {told} conversations instead of one"]


def output_again(session: Session, history: str) -> list[str]:
    return ["the history is told again in the output"] if history in written(session, "user_message_chunk") else []


def failed(session: Session) -> list[str]:
    return [f"a closed session is told as failed: {session.failures!r}"] if session.failures else []


class AssistantSessionConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    async def test_a_prompt_gets_its_reply_within_its_turn(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        session = await held(assistant_adapter, assistant_scripted(Replying(text=REPLY)))
        nothing_wrong([*turn_unframed(session), *unsaid(session, [REPLY])])

    async def test_a_tool_call_of_the_assistant_itself_is_no_agent(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = CallingATool(tool_call_id="call-1", title="Read the notes", content="Three notes.")
        nothing_wrong(told_as_an_agent(await held(assistant_adapter, assistant_scripted(scenario)), scenario))

    async def test_a_subagent_is_told_with_its_latest_action_then_its_last_message_and_never_said(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = RunningASubagent(
            session_id="child-1", title="Explore", action="Read notes.md", message="Three notes.", background=False
        )
        session = await held(assistant_adapter, assistant_scripted(scenario), talk=_until_completed)
        nothing_wrong([*untold_subagent(session, scenario), *unsaid(session, [])])

    async def test_the_end_of_a_background_subagent_is_told_after_the_turn(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = RunningASubagent(
            session_id="child-2", title="Explore", action="Read notes.md", message="Three notes.", background=True
        )
        session = await held(assistant_adapter, assistant_scripted(scenario), talk=_until_completed)
        nothing_wrong([*untold_subagent(session, scenario), *told_within_the_turn(session, scenario)])

    async def test_without_a_session_to_reload_a_new_one_starts_without_a_notice(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        session = await held(assistant_adapter, assistant_scripted(Replying(text=REPLY)))
        nothing_wrong([*unnoticed(session, 0), *unsaid(session, [REPLY])])

    async def test_a_restarted_session_is_loaded_remembers_and_tells_none_of_its_history(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = Remembering(history=HISTORY, remembered=REMEMBERED, fresh=FRESH, resumes=False)
        nothing_wrong(unremembered(await restarted(assistant_adapter, assistant_scripted(scenario))))

    async def test_a_restarted_session_is_resumed_remembers_and_tells_none_of_its_history(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = Remembering(history=HISTORY, remembered=REMEMBERED, fresh=FRESH, resumes=True)
        nothing_wrong(unremembered(await restarted(assistant_adapter, assistant_scripted(scenario))))

    async def test_a_session_closed_by_a_goodbye_is_not_reloaded_by_the_next_one(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = Remembering(history=HISTORY, remembered=REMEMBERED, fresh=FRESH, resumes=True)
        session = await restarted(assistant_adapter, assistant_scripted(scenario), talk=_until_closed)
        nothing_wrong([*unsaid(session, [FRESH]), *unnoticed(session, 0)])

    async def test_a_session_the_assistant_cannot_reload_starts_anew_and_is_told(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        session = await restarted(assistant_adapter, assistant_scripted(Forgetting(remembered=REMEMBERED, fresh=FRESH)))
        nothing_wrong([*unsaid(session, [FRESH]), *unnoticed(session, 1)])

    async def test_an_accepted_command_is_granted(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = AskingForACommand(command=f"{ACCEPTED_COMMAND} -l notes", granted=GRANTED, refused=REFUSED)
        nothing_wrong(unsaid(await held(assistant_adapter, assistant_scripted(scenario)), [ANNOUNCEMENT, GRANTED]))

    async def test_a_tool_of_an_accepted_server_is_granted(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = AskingForAServerTool(server=ACCEPTED_SERVER, tool="search", granted=GRANTED, refused=REFUSED)
        nothing_wrong(unsaid(await held(assistant_adapter, assistant_scripted(scenario)), [ANNOUNCEMENT, GRANTED]))

    async def test_a_command_not_accepted_is_refused_and_the_refusal_is_told(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = AskingForACommand(command="rm -r notes", granted=GRANTED, refused=REFUSED)
        session = await held(assistant_adapter, assistant_scripted(scenario))
        nothing_wrong(unsaid(session, [ANNOUNCEMENT, refused("rm"), REFUSED]))

    async def test_an_accepted_command_joined_to_another_by_the_shell_is_refused(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = AskingForACommand(command=f"{ACCEPTED_COMMAND} && rm -r notes", granted=GRANTED, refused=REFUSED)
        nothing_wrong(
            unsaid(
                await held(assistant_adapter, assistant_scripted(scenario)),
                [ANNOUNCEMENT, refused(ACCEPTED_COMMAND), REFUSED],
            )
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
        session = await held(assistant_adapter, assistant_scripted(scenario), stopped=True)
        nothing_wrong(unsaid(session, [ANNOUNCEMENT, REFUSED]))

    async def test_a_cancel_reaches_the_assistant_and_leaves_its_tools_allowed(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = Cancelling(command=ACCEPTED_COMMAND, granted=GRANTED, refused=REFUSED)
        session = await held(assistant_adapter, assistant_scripted(scenario), talk=_cancelled_then_asked_again)
        nothing_wrong(unsaid(session, [RUNNING, GRANTED, CANCELLED, GRANTED]))

    async def test_a_closed_session_ends_without_a_failure(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        nothing_wrong(failed(await held(assistant_adapter, assistant_scripted(Replying(text=REPLY)))))

    async def test_an_assistant_that_dies_ends_the_session_as_stopped_while_running(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        nothing_wrong(unfailed(await held(assistant_adapter, assistant_scripted(Crashing()), talk=_forever)))

    async def test_the_text_the_assistant_writes_is_never_said_and_reminds_it_once(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = Writing(text="Here is what I found.", question=QUESTION)
        nothing_wrong(prompted(await held(assistant_adapter, assistant_scripted(scenario), talk=_asked_again), 2))

    async def test_the_words_prompted_and_the_text_written_are_output_in_order_in_one_conversation(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = Writing(text="Here is what I found.", question=QUESTION)
        session = await held(assistant_adapter, assistant_scripted(scenario), talk=_asked_again)
        nothing_wrong([*unwritten(session, "Here is what I found."), *conversations_output(session)])

    async def test_the_output_of_a_subagent_is_told_in_the_conversation_of_its_agent(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = RunningASubagent(
            session_id="child-3", title="Explore", action="Read notes.md", message="Three notes.", background=False
        )
        session = await held(assistant_adapter, assistant_scripted(scenario), talk=_until_completed)
        nothing_wrong(conversations_output(session))

    async def test_a_session_loaded_again_tells_none_of_its_history_in_the_output(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = Remembering(history=HISTORY, remembered=REMEMBERED, fresh=FRESH, resumes=False)
        nothing_wrong(output_again(await restarted(assistant_adapter, assistant_scripted(scenario)), HISTORY))

    async def test_a_turn_without_text_ends_in_silence_without_a_reminder(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = Writing(text="", question=QUESTION)
        nothing_wrong(prompted(await held(assistant_adapter, assistant_scripted(scenario), talk=_asked_again), 1))

    async def test_a_goodbye_is_said_and_ends_the_session(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        session = await held(assistant_adapter, assistant_scripted(SayingGoodbye(text="See you.")))
        nothing_wrong([*unended(session, "See you."), *failed(session)])

    async def test_the_assistant_reads_the_board_of_the_bridge(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        session = await held(assistant_adapter, assistant_scripted(ReadingTheBoard()))
        nothing_wrong(unsaid(session, [ANNOUNCEMENT, BOARD]))

    async def test_the_assistant_gets_the_voice_instructions_of_the_bridge(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        session = await held(assistant_adapter, assistant_scripted(ReadingTheInstructions()))
        nothing_wrong(unsaid(session, [WORDS.instructions]))

    async def test_the_assistant_plays_a_clip(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = PlayingAClip(path="/clips/take.wav", label="Here it is.")
        nothing_wrong(unplayed(await held(assistant_adapter, assistant_scripted(scenario)), scenario))

    async def test_the_assistant_stops_the_clip(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        nothing_wrong(unstopped(await held(assistant_adapter, assistant_scripted(StoppingTheClip()))))

    async def test_the_assistant_listens_to_what_the_user_names(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        session = await held(assistant_adapter, assistant_scripted(ListeningTo(name="Jazz")))
        nothing_wrong(unsaid(session, [ANNOUNCEMENT, "listening to Jazz"]))

    async def test_a_tool_asked_for_before_speaking_is_refused_in_silence_and_the_assistant_told_to_speak_first(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = AskingBeforeSpeaking(
            command=ACCEPTED_COMMAND, granted=GRANTED, refused=REFUSED, announcement=ANNOUNCEMENT
        )
        session = await held(assistant_adapter, assistant_scripted(scenario))
        nothing_wrong([*unsaid(session, [REFUSED, ANNOUNCEMENT]), *turns_told(session)])

    async def test_a_tool_used_before_speaking_cancels_the_turn_and_the_assistant_is_told_to_speak_first(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        scenario = CallingBeforeSpeaking(
            tool_call_id="call-2", title="Read the notes", content="Three notes.", announcement=ANNOUNCEMENT
        )
        session = await held(assistant_adapter, assistant_scripted(scenario))
        nothing_wrong([*unsaid(session, [ANNOUNCEMENT, CANCELLED]), *turns_told(session)])

    async def test_a_tool_of_the_bridge_used_before_speaking_is_refused_with_the_reason(
        self, assistant_adapter: AssistantAdapter, assistant_scripted: Scripted
    ) -> None:
        session = await held(assistant_adapter, assistant_scripted(ReadingTheBoardBeforeSpeaking()))
        nothing_wrong(unsaid(session, [WORDS.unannounced]))
