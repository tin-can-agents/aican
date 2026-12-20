import inspect
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Final, assert_never

import anyio
import pytest
from acp.client.connection import ClientSideConnection
from aican_assistant.ports import (
    AcceptedTools,
    Assistant,
    Bridge,
    Prompt,
    ToolCall,
    ToolCallCompleted,
    ToolServer,
    TurnEnded,
    TurnStarted,
    Unsaid,
    Update,
)
from aican_assistant.ports import AgentMessageChunk as AgentMessage
from aican_assistant_acp.adapter import AcpAssistantAdapter
from aican_assistant_acp.settings import REQUEST_PARAMETERS
from aican_kernel.adapter import Context, Section
from aican_kernel.events import Ready
from aican_kernel.problems import Category
from aican_testing.acp_agent import LAST_WORDS, LATER, SESSION_ID, launch
from aican_testing.assistant_conformance import (
    ACCEPTED,
    ANNOUNCEMENT,
    WAIT,
    WORDS,
    AskingBeforeSpeaking,
    AskingForACommand,
    AskingForAServerTool,
    AssistantConformance,
    AssistantSessionConformance,
    CallingATool,
    CallingBeforeSpeaking,
    Cancelling,
    Crashing,
    Forgetting,
    ListeningTo,
    PlayingAClip,
    ReadingTheBoard,
    ReadingTheBoardBeforeSpeaking,
    ReadingTheInstructions,
    Remembering,
    Replying,
    RunningASubagent,
    SayingGoodbye,
    Scenario,
    Scripted,
    Session,
    StoppingTheClip,
    Writing,
    bridge_of,
)
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing

CRASH: Final = 3
QUICK: Final = 1000
DEATHLESS: Final = 99
LAUNCHES: Final = 3


def recalling(remembered: str, fresh: str) -> dict[str, object]:
    return {"recall": {"remembered": remembered, "fresh": fresh}}


def subagent_of(scenario: RunningASubagent) -> dict[str, object]:
    subagent = {"id": scenario.session_id, "title": scenario.title, "action": scenario.action}
    told = {**subagent, "message": scenario.message}
    return {"subagent": {**told, "background": "yes"} if scenario.background else told}


type Stepped = (
    Replying
    | SayingGoodbye
    | ReadingTheBoard
    | ReadingTheInstructions
    | PlayingAClip
    | StoppingTheClip
    | ListeningTo
    | CallingATool
    | AskingForACommand
    | AskingForAServerTool
    | Crashing
)


def voiced(
    scenario: SayingGoodbye | ReadingTheBoard | ReadingTheInstructions | PlayingAClip | StoppingTheClip | ListeningTo,
) -> dict[str, object]:
    match scenario:
        case SayingGoodbye(text=text):
            return {"goodbye": text}
        case ReadingTheBoard():
            return {"board": True}
        case ReadingTheInstructions():
            return {"instructions": True}
        case PlayingAClip(path=path, label=label):
            return {"play": {"path": path, "label": label}}
        case StoppingTheClip():
            return {"stop_clip": True}
        case ListeningTo(name=name):
            return {"listen": {"name": name}}
        case _:
            assert_never(scenario)


def step_of(scenario: Stepped) -> dict[str, object]:
    match scenario:
        case Replying(text=text):
            return {"say": text}
        case (
            SayingGoodbye()
            | ReadingTheBoard()
            | ReadingTheInstructions()
            | PlayingAClip()
            | StoppingTheClip()
            | ListeningTo()
        ):
            return voiced(scenario)
        case CallingATool(tool_call_id=tool_call_id, title=title, content=content):
            return {"tool": {"id": tool_call_id, "title": title, "content": content}}
        case AskingForACommand(command=command, granted=granted, refused=refused):
            raw: dict[str, object] = {"command": command, "timeout": QUICK}
            asked: dict[str, object] = {"title": f"`{command}`", "kind": "execute", "rawInput": raw}
            return {"ask": asked, "granted": granted, "refused": refused}
        case AskingForAServerTool(server=server, tool=tool, granted=granted, refused=refused):
            asked = {"title": f"mcp__tool-{server}__{tool}", "kind": "other", "rawInput": {}}
            return {"ask": asked, "granted": granted, "refused": refused}
        case Crashing():
            return {"crash": CRASH}
        case _:
            assert_never(scenario)


ANNOUNCED: Final = {"say": ANNOUNCEMENT}


def told_first(then: list[object], before: dict[str, object]) -> list[object]:
    return [{"when": {"starts": WORDS.unannounced, "then": then, "otherwise": [before]}}]


def before_speaking(
    scenario: AskingBeforeSpeaking | CallingBeforeSpeaking | ReadingTheBoardBeforeSpeaking,
) -> list[object]:
    match scenario:
        case AskingBeforeSpeaking(command=command, granted=granted, refused=refused, announcement=announcement):
            asked = step_of(AskingForACommand(command=command, granted=granted, refused=refused))
            return told_first([{"say": announcement}], asked)
        case CallingBeforeSpeaking(tool_call_id=tool_call_id, title=title, content=content, announcement=announcement):
            called: dict[str, object] = {"tool": {"id": tool_call_id, "title": title, "content": content}}
            return told_first([{"say": announcement}, {"cancelled": True}], called)
        case ReadingTheBoardBeforeSpeaking():
            return [{"board": True}]
        case _:
            assert_never(scenario)


def announced(
    scenario: Stepped | AskingBeforeSpeaking | CallingBeforeSpeaking | ReadingTheBoardBeforeSpeaking,
) -> list[object]:
    match scenario:
        case AskingBeforeSpeaking() | CallingBeforeSpeaking() | ReadingTheBoardBeforeSpeaking():
            return before_speaking(scenario)
        case Replying() | SayingGoodbye() | ReadingTheInstructions() | Crashing():
            return [step_of(scenario)]
        case _:
            return [ANNOUNCED, step_of(scenario)]


def script_of(scenario: Scenario) -> dict[str, object]:
    match scenario:
        case Remembering(history=history, remembered=remembered, fresh=fresh, resumes=resumes):
            turn = [recalling(remembered, fresh)]
            return {"loads": not resumes, "resumes": resumes, "history": history, "turn": turn}
        case Forgetting(remembered=remembered, fresh=fresh):
            return {"loads": True, "forgets": True, "turn": [recalling(remembered, fresh)]}
        case RunningASubagent():
            return {"turn": [subagent_of(scenario)]}
        case Cancelling(command=command, granted=granted, refused=refused):
            asked = step_of(AskingForACommand(command=command, granted=granted, refused=refused))
            return {"turn": [{"cancelled": True}, asked]}
        case Writing(text=text, question=question):
            return {"turn": [{"count": {"text": text, "question": question}}]}
        case _:
            return {"turn": announced(scenario)}


def section_of(script: dict[str, object], saved: Path) -> Section:
    command, args = launch(script)
    return {"command": command, "args": list(args), "session_file": str(saved / "session")}


def scripted(saved: Path, scenario: Scenario) -> Section:
    return section_of(script_of(scenario), saved)


class TestAcpConforms(AssistantConformance, AssistantSessionConformance, AdapterConformance):
    @pytest.fixture
    def assistant_adapter(self) -> AcpAssistantAdapter:
        return AcpAssistantAdapter()

    @pytest.fixture
    def assistant_section(self) -> Section:
        return {"command": "agent", "args": ["--acp"], "environment": {"PROTOCOL": "v1"}}

    @pytest.fixture
    def assistant_scripted(self, tmp_path: Path) -> Scripted:
        return partial(scripted, tmp_path)

    @pytest.fixture
    def adapter(self, assistant_adapter: AcpAssistantAdapter) -> AcpAssistantAdapter:
        return assistant_adapter

    @pytest.fixture
    def section(self, assistant_section: Section) -> Section:
        return assistant_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


pytestmark = pytest.mark.anyio


def test_a_section_without_a_command_is_refused() -> None:
    assert [problem.detail for problem in AcpAssistantAdapter().problems({})] == ["command"]


def test_the_wait_for_an_unanswering_agent_and_the_limit_of_text_unsaid_apply_on_a_reload() -> None:
    assert AcpAssistantAdapter().reloadable == frozenset({"unanswered_after", "unsaid_ratio", "unsaid_floor"})


def test_the_adapter_runs_everywhere() -> None:
    assert AcpAssistantAdapter().available()


async def test_the_wait_for_an_unanswering_agent_is_read_from_the_section_reloaded() -> None:
    reload = context("assistant", {"command": "agent", "unanswered_after": 9.0})
    async with AcpAssistantAdapter().opened({"command": "agent", "unanswered_after": 4.0}, reload) as peer:
        assert peer.unanswered_after == 9.0


async def test_the_traces_name_the_agent_launched() -> None:
    async with AcpAssistantAdapter().opened({"command": "agent"}, context("assistant", {"command": "agent"})) as peer:
        assert peer.attributes == {"aican.assistant.command": "agent"}


HELLO: Final = Prompt(text="Hello.", notes=())


type Talk = Callable[[Session, Assistant], Awaitable[None]]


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


def dying(times: int, saved: Path) -> Section:
    _ = (saved / "session").write_text(SESSION_ID, encoding="utf-8")
    script: dict[str, object] = {
        "resumes": True,
        "dies": {"times": times, "tally": str(saved / "tally")},
        "turn": [recalling("We met.", "Hello.")],
    }
    return {**section_of(script, saved), "relaunch_after": 0}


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
    context = Context(brick="assistant", clock=time.monotonic, publish=session.publish, section=lambda: section)
    async with AcpAssistantAdapter().opened(section, context) as peer:

        async def converse(assistant: Assistant) -> None:
            if stopping:
                await stopped_then_prompted(session, assistant, peer.tool_refusal.hoist)
            else:
                await talk(session, assistant)

        with anyio.fail_after(WAIT):
            await peer.serve(bridged(replace(bridge_of(session), accepted=accepted)), converse)
    return session


async def held_after_reload(opened: Section, reloaded: Section, talk: Talk) -> Session:
    session = Session()
    context = Context(brick="assistant", clock=time.monotonic, publish=session.publish, section=lambda: reloaded)
    async with AcpAssistantAdapter().opened(opened, context) as peer:

        async def converse(assistant: Assistant) -> None:
            await talk(session, assistant)

        with anyio.fail_after(WAIT):
            await peer.serve(bridge_of(session), converse)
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


async def test_a_prompt_reaches_the_agent_without_meta(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"echo": True}]}, tmp_path), prompted)
    assert session.spoken == ["Hello. {}"]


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


async def test_a_prompt_the_agent_refuses_is_said_to_have_failed(tmp_path: Path) -> None:
    session = await held(section_of({"refuses": True}, tmp_path), prompted)
    assert session.spoken == [WORDS.failed_prompt]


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
    session = await held(section_of({"turn": [{"say": "Let me look."}, step]}, tmp_path), prompted)
    assert session.spoken == ["Let me look.", "rm is refused", "not run"]


LISTED: Final = {"ask": {"title": "`ls`", "kind": "execute", "rawInput": {"command": "ls", "timeout": 1000}}}
ASKED_FOR_LS: Final[dict[str, object]] = {**LISTED, "granted": "ran", "refused": "not run"}
READ: Final[dict[str, object]] = {"tool": {"id": "r1", "title": "Read notes.md", "content": "Three notes."}}
REPLY_BEGUN: Final = {
    "sessionUpdate": "tool_call",
    "toolCallId": "s1",
    "title": "mcp__voice__reply",
    "status": "pending",
}


async def test_a_tool_the_agent_uses_before_speaking_cancels_its_turn_and_tells_it_the_words_again(
    tmp_path: Path,
) -> None:
    script: dict[str, object] = {"turn": told_first([{"echo": True}, {"cancelled": True}], READ)}
    session = await held(section_of(script, tmp_path), prompted)
    assert session.spoken == [f"{WORDS.unannounced} Hello. {{}}", "cancelled"]


async def test_a_tool_the_agent_asks_for_before_speaking_is_refused_in_silence(tmp_path: Path) -> None:
    script: dict[str, object] = {"turn": told_first([{"say": "Let me look."}], ASKED_FOR_LS)}
    session = await held(section_of(script, tmp_path), prompted)
    assert session.spoken == ["not run", "Let me look."]


async def test_a_turn_whose_tools_were_refused_is_told_once_from_its_start_to_its_end(tmp_path: Path) -> None:
    script: dict[str, object] = {"turn": told_first([{"say": "Let me look."}], READ)}
    session = await held(section_of(script, tmp_path), prompted)
    assert [type(update) for update in session.updates if not isinstance(update, AgentMessage)] == [
        TurnStarted,
        TurnEnded,
    ]


async def test_a_tool_the_agent_uses_before_speaking_again_ends_its_turn(tmp_path: Path) -> None:
    script: dict[str, object] = {"turn": told_first([{"pause": LATER}, READ], READ)}
    session = await held(section_of(script, tmp_path), prompted)
    assert [type(update) for update in session.updates] == [TurnStarted, TurnEnded]


async def test_a_tool_a_subagent_asks_for_before_the_agent_speaks_is_answered_as_ever(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{**ASKED_FOR_LS, "session": "child-1"}]}, tmp_path), prompted)
    assert session.spoken == ["ran"]


async def test_a_tool_of_the_bridge_the_agent_calls_before_speaking_is_refused_with_the_reason(
    tmp_path: Path,
) -> None:
    session = await held(section_of({"turn": [{"board": True}]}, tmp_path), prompted)
    assert session.spoken == [WORDS.unannounced]


async def test_the_agent_that_speaks_first_uses_its_tools(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"say": "Let me look."}, ASKED_FOR_LS]}, tmp_path), prompted)
    assert session.spoken == ["Let me look.", "ran"]


async def test_a_reply_begun_before_a_tool_lets_the_tool_through(tmp_path: Path) -> None:
    turn: list[object] = [{"update": REPLY_BEGUN}, READ, {"say": "Let me look."}, {"cancelled": True}]
    session = await held(section_of({"turn": turn}, tmp_path), prompted)
    assert session.spoken == ["Let me look.", "running"]


async def test_the_agent_uses_its_tools_in_a_turn_the_bridge_starts(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [ASKED_FOR_LS]}, tmp_path), told)
    assert session.spoken == ["ran"]


async def test_an_agent_of_another_protocol_could_not_start(tmp_path: Path) -> None:
    session = await held(section_of({"protocol": 2}, tmp_path), prompted)
    assert session.failures == [Category.COULD_NOT_START]


async def test_an_agent_that_cannot_be_launched_could_not_start() -> None:
    session = await held({"command": "/nonexistent/agent"}, prompted)
    assert session.failures == [Category.COULD_NOT_START]


async def test_an_agent_that_keeps_dying_while_its_session_resumes_could_not_start(tmp_path: Path) -> None:
    session = await held(dying(DEATHLESS, tmp_path), prompted)
    assert session.failures == [Category.COULD_NOT_START]


async def test_an_agent_that_dies_while_its_session_resumes_is_launched_again_on_the_same_session(
    tmp_path: Path,
) -> None:
    session = await held(dying(1, tmp_path), prompted)
    assert session.spoken == ["We met."]


async def test_an_agent_that_keeps_dying_is_launched_twice_more_by_default(tmp_path: Path) -> None:
    _ = await held(dying(DEATHLESS, tmp_path), prompted)
    assert len((tmp_path / "tally").read_text(encoding="utf-8")) == LAUNCHES


@pytest.mark.parametrize("names", [("…",), ("my notes", "My-Notes")])
async def test_accepted_tools_that_cannot_each_have_their_server_could_not_start(
    names: tuple[str, ...], tmp_path: Path
) -> None:
    servers = tuple(ToolServer(name=name, command="serve", args=()) for name in names)
    session = await held(
        section_of({}, tmp_path), prompted, accepted=AcceptedTools(servers=servers, commands=(), secrets=())
    )
    assert session.failures == [Category.COULD_NOT_START]


BACKGROUND_CALL: Final = {
    "sessionUpdate": "tool_call_update",
    "toolCallId": "b1",
    "title": "`sleep 60`",
    "status": "completed",
    "rawInput": {"command": "sleep 60", "description": "Wait", "run_in_background": True},
    "_meta": {"claudeCode": {"toolName": "Bash"}},
}


async def noted(session: Session, assistant: Assistant) -> None:
    await assistant.prompt(Prompt(text="Hello.", notes=("The music was paused.",)))
    await session.ended.wait()
    await assistant.close()


async def test_the_notes_of_the_bridge_reach_the_agent_before_the_words(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"echo": True}]}, tmp_path), noted)
    assert session.spoken == ["The music was paused. Hello. {}"]


def billed(origin: object) -> dict[str, object]:
    return {
        "sessionUpdate": "usage_update",
        "used": 1,
        "size": 2,
        "cost": {"amount": 0.1, "currency": "USD"},
        "_meta": {"_claude/origin": origin},
    }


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


def unsaid_told(session: Session) -> list[Unsaid]:
    return [update for update in session.updates if isinstance(update, Unsaid)]


async def test_a_reminder_of_text_unsaid_tells_the_ratio_and_floor_of_the_settings(tmp_path: Path) -> None:
    section = {**section_of({"turn": [{"write": "Done."}]}, tmp_path), "unsaid_ratio": 5, "unsaid_floor": 40}
    session = await held(section, prompted)
    assert unsaid_told(session) == [Unsaid(said=0, written=5, ratio=5, floor=40, text="Done.")]


async def test_a_reminder_of_text_unsaid_tells_the_ratio_and_floor_of_the_section_reloaded(tmp_path: Path) -> None:
    section = section_of({"turn": [{"write": "Done."}]}, tmp_path)
    session = await held_after_reload(section, {**section, "unsaid_ratio": 7, "unsaid_floor": 60}, prompted)
    assert unsaid_told(session) == [Unsaid(said=0, written=5, ratio=7, floor=60, text="Done.")]


def counted_work(session: Session) -> list[object]:
    return [update for update in session.updates if isinstance(update, ToolCall | ToolCallCompleted)]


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


def asking_to_run(raw_input: dict[str, object]) -> dict[str, object]:
    asked = {"title": "`ls`", "kind": "execute", "rawInput": raw_input}
    return {"turn": [{"say": "Let me look."}, {"ask": asked, "granted": "ran", "refused": "not run"}, {"echo": True}]}


async def test_a_foreground_command_of_the_main_agent_without_a_timeout_is_refused_and_handed_out(
    tmp_path: Path,
) -> None:
    session = await held(section_of(asking_to_run({"command": "ls"}), tmp_path), prompted)
    assert session.spoken == [
        "Let me look.",
        "not run",
        "Hello. {}",
        "Let me look.",
        "not run",
        "Hand it out within 3 s. {}",
    ]


async def test_a_foreground_command_of_the_main_agent_within_the_limit_runs(tmp_path: Path) -> None:
    session = await held(section_of(asking_to_run({"command": "ls", "timeout": 2000}), tmp_path), prompted)
    assert session.spoken == ["Let me look.", "ran", "Hello. {}"]


async def test_the_sign_in_status_the_agent_tells_is_no_error(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    notification = {"method": "auth/status_update", "params": {"state": "authenticated"}}
    _ = await held(section_of({"turn": [{"notification": notification}, {"echo": True}]}, tmp_path), prompted)
    assert [record.getMessage() for record in caplog.records if record.name == "acp.connection"] == []


SESSION_META: Final = {"com.example/compaction": {"enabled": True, "window": 200000}}


META: Final = '{"com.example/compaction": {"enabled": true, "window": 200000}}'


def with_session_meta(script: dict[str, object], saved: Path) -> Section:
    return {**section_of(script, saved), "session_meta": SESSION_META}


async def test_a_new_session_carries_the_meta_of_the_settings_as_it_is(tmp_path: Path) -> None:
    session = await held(with_session_meta({"turn": [{"meta": True}]}, tmp_path), prompted)
    assert session.spoken == [META]


async def test_a_loaded_session_carries_the_meta_of_the_settings_as_it_is(tmp_path: Path) -> None:
    _ = (tmp_path / "session").write_text(SESSION_ID, encoding="utf-8")
    session = await held(with_session_meta({"loads": True, "turn": [{"meta": True}]}, tmp_path), prompted)
    assert session.spoken == [META]


async def test_a_resumed_session_carries_the_meta_of_the_settings_as_it_is(tmp_path: Path) -> None:
    _ = (tmp_path / "session").write_text(SESSION_ID, encoding="utf-8")
    session = await held(with_session_meta({"resumes": True, "turn": [{"meta": True}]}, tmp_path), prompted)
    assert session.spoken == [META]


async def test_a_session_without_meta_in_the_settings_carries_none(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"meta": True}]}, tmp_path), prompted)
    assert session.spoken == ["null"]


def parameters_of(*methods: Callable[..., object]) -> frozenset[str]:
    return frozenset(
        name
        for method in methods
        for name, parameter in inspect.signature(method).parameters.items()
        if name != "self" and parameter.kind is not parameter.VAR_KEYWORD
    )


def test_the_refused_keys_are_the_parameters_of_the_requests_that_open_a_session() -> None:
    opening = (ClientSideConnection.new_session, ClientSideConnection.load_session, ClientSideConnection.resume_session)
    assert parameters_of(*opening) == REQUEST_PARAMETERS


COMPACTING: Final = 1.0
AGAIN: Final = Prompt(text="Again.", notes=())


def compacting_told(told: anyio.Event) -> Callable[[Bridge], Bridge]:
    def bridged(bridge: Bridge) -> Bridge:
        async def heard(update: Update) -> None:
            await bridge.heard(update)
            if update == AgentMessage(text=WORDS.compacting, recording=None, closing=False):
                told.set()

        return replace(bridge, heard=heard)

    return bridged


def prompted_while_compacting(told: anyio.Event) -> Talk:
    async def talk(session: Session, assistant: Assistant) -> None:
        await assistant.prompt(HELLO)
        await told.wait()
        await assistant.prompt(AGAIN)
        await session.ended.wait()
        await assistant.close()

    return talk


def compacting_first(seconds: float) -> dict[str, object]:
    first = [{"compact": seconds}, {"echo": True}]
    return {"turn": [{"when": {"starts": HELLO.text, "then": first, "otherwise": [{"echo": True}]}}]}


def compaction_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    lines = [record.getMessage() for record in caplog.records if record.name.endswith(".engine")]
    return [re.sub(r"\d+\.\d", "N", line) for line in lines if "compact" in line]


async def test_the_agent_compacting_its_context_is_said(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [{"compact": 0}]}, tmp_path), prompted)
    assert session.spoken == [WORDS.compacting, WORDS.compacted]


async def test_the_words_said_while_the_agent_compacts_its_context_reach_it_once_it_is_done(tmp_path: Path) -> None:
    told = anyio.Event()
    section = section_of(compacting_first(COMPACTING), tmp_path)
    session = await held(section, prompted_while_compacting(told), bridged=compacting_told(told))
    assert session.spoken == [WORDS.compacting, WORDS.still_compacting, WORDS.compacted, "Hello. {}", "Again. {}"]


async def test_the_compaction_of_the_agent_is_logged_with_its_duration(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    _ = await held(section_of({"turn": [{"compact": 0}]}, tmp_path), prompted)
    assert compaction_lines(caplog) == ["the agent compacts its context", "the agent compacted its context in N s"]


def error_output_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name.endswith(".engine") and LAST_WORDS in record.getMessage()
    ]


async def test_what_the_agent_writes_on_its_error_output_is_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    _ = await held(dying(1, tmp_path), prompted)
    assert error_output_lines(caplog) == [f"the agent wrote on its error output: {LAST_WORDS}"]


def compaction(status: str) -> dict[str, object]:
    return {"update": {"sessionUpdate": "compaction_update", "compactionId": "c1", "status": status}}


async def test_a_compaction_the_agent_tells_twice_is_said_once(tmp_path: Path) -> None:
    script: dict[str, object] = {
        "turn": [compaction("in_progress"), compaction("in_progress"), compaction("completed")]
    }
    session = await held(section_of(script, tmp_path), prompted)
    assert session.spoken == [WORDS.compacting, WORDS.compacted]


async def test_the_end_of_a_compaction_never_told_says_nothing(tmp_path: Path) -> None:
    session = await held(section_of({"turn": [compaction("failed")]}, tmp_path), prompted)
    assert session.spoken == []
