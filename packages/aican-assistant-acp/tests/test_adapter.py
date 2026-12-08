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
    Crashing,
    Replying,
    Scenario,
    Scripted,
)
from aican_testing.conformance import context

CRASH: Final = 3


def step_of(scenario: Scenario) -> dict[str, object]:
    match scenario:
        case Replying(text=text):
            return {"say": text}
        case CallingATool(tool_call_id=tool_call_id, title=title, content=content):
            return {"tool": {"id": tool_call_id, "title": title, "content": content}}
        case AskingForACommand(command=command, granted=granted, refused=refused):
            asked: dict[str, object] = {"title": f"`{command}`", "kind": "execute", "rawInput": {"command": command}}
            return {"ask": asked, "granted": granted, "refused": refused}
        case AskingForAServerTool(server=server, tool=tool, granted=granted, refused=refused):
            asked = {"title": f"mcp__tool-{server}__{tool}", "kind": "other", "rawInput": {}}
            return {"ask": asked, "granted": granted, "refused": refused}
        case Crashing():
            return {"crash": CRASH}
        case _:
            assert_never(scenario)


def section_of(script: dict[str, object]) -> Section:
    command, args = launch(script)
    return {"command": command, "args": list(args)}


def scripted(scenario: Scenario) -> Section:
    return section_of({"turn": [step_of(scenario)]})


class TestAcpConforms(AssistantConformance, AssistantSessionConformance):
    @pytest.fixture
    def assistant_adapter(self) -> AcpAssistantAdapter:
        return AcpAssistantAdapter()

    @pytest.fixture
    def assistant_section(self) -> Section:
        return {"command": "agent", "args": ["--acp"], "environment": {"PROTOCOL": "v1"}}

    @pytest.fixture
    def assistant_scripted(self) -> Scripted:
        return scripted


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
