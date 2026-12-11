from functools import partial
from pathlib import Path
from typing import Final, assert_never

import pytest
from aican_assistant_acp.adapter import AcpAssistantAdapter
from aican_kernel.adapter import Section
from aican_testing.acp_agent import launch
from aican_testing.assistant_conformance import (
    AskingForACommand,
    AskingForAServerTool,
    AssistantConformance,
    AssistantSessionConformance,
    CallingATool,
    Cancelling,
    Crashing,
    Forgetting,
    ListeningTo,
    PlayingAClip,
    ReadingTheBoard,
    ReadingTheInstructions,
    Remembering,
    Replying,
    RunningASubagent,
    SayingGoodbye,
    Scenario,
    Scripted,
    StoppingTheClip,
    Writing,
)
from aican_testing.conformance import context

CRASH: Final = 3
QUICK: Final = 1000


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
            return {"turn": [step_of(scenario)]}


def section_of(script: dict[str, object], saved: Path) -> Section:
    command, args = launch(script)
    return {"command": command, "args": list(args), "session_file": str(saved / "session")}


def scripted(saved: Path, scenario: Scenario) -> Section:
    return section_of(script_of(scenario), saved)


class TestAcpConforms(AssistantConformance, AssistantSessionConformance):
    @pytest.fixture
    def assistant_adapter(self) -> AcpAssistantAdapter:
        return AcpAssistantAdapter()

    @pytest.fixture
    def assistant_section(self) -> Section:
        return {"command": "agent", "args": ["--acp"], "environment": {"PROTOCOL": "v1"}}

    @pytest.fixture
    def assistant_scripted(self, tmp_path: Path) -> Scripted:
        return partial(scripted, tmp_path)


pytestmark = pytest.mark.anyio


def test_a_section_without_a_command_is_refused() -> None:
    assert [problem.detail for problem in AcpAssistantAdapter().problems({})] == ["command"]


def test_the_wait_for_an_unanswering_agent_applies_on_a_reload() -> None:
    assert AcpAssistantAdapter().reloadable == frozenset({"unanswered_after"})


def test_the_adapter_runs_everywhere() -> None:
    assert AcpAssistantAdapter().available()


async def test_the_traces_name_the_agent_launched() -> None:
    async with AcpAssistantAdapter().opened({"command": "agent"}, context("assistant")) as peer:
        assert peer.attributes == {"aican.assistant.command": "agent"}
