from typing import Final

import pytest
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, said_nothing
from aican_testing.tool_description_conformance import ToolDescriptionConformance
from aican_tool_description.discovery import tool_description_adapter
from aican_tool_description.ports import Misdeclared
from aican_tool_description.tools import Presented, Server, Tool
from aican_tool_description_mcp.adapter import McpToolDescriptionAdapter

ADAPTER: Final = McpToolDescriptionAdapter()
CHRONO: Final = Tool(alias="chrono", command=None, declared={"mcp": {"command": "chrono", "args": ["serve", "a b"]}})


class TestTheMcpToolDescriptionConforms(ToolDescriptionConformance, AdapterConformance):
    @pytest.fixture
    def tool_description_adapter(self) -> McpToolDescriptionAdapter:
        return McpToolDescriptionAdapter()

    @pytest.fixture
    def tool_description_section(self) -> Section:
        return {"timeout": 5.0}

    @pytest.fixture
    def adapter(self, tool_description_adapter: McpToolDescriptionAdapter) -> McpToolDescriptionAdapter:
        return tool_description_adapter

    @pytest.fixture
    def section(self, tool_description_section: Section) -> Section:
        return tool_description_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


def test_the_adapter_is_found_by_the_name_mcp() -> None:
    assert isinstance(tool_description_adapter("mcp"), McpToolDescriptionAdapter)


def test_it_is_available_everywhere() -> None:
    assert McpToolDescriptionAdapter().available()


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [each.detail for each in McpToolDescriptionAdapter().problems({"volume": 1})] == ["volume"]


@pytest.mark.parametrize("timeout", [0, -1.0, "soon"])
def test_a_timeout_that_is_no_duration_is_refused(timeout: object) -> None:
    assert [each.detail for each in McpToolDescriptionAdapter().problems({"timeout": timeout})] == ["timeout"]


def test_the_server_of_a_tool_is_declared_with_its_arguments() -> None:
    assert ADAPTER.declared({"mcp": {"command": "chrono"}}) == {"mcp": {"command": "chrono", "args": []}}


def test_a_server_without_its_program_is_misdeclared() -> None:
    answer = ADAPTER.declared({"mcp": {"args": []}})
    assert isinstance(answer, Misdeclared)
    assert [each.detail for each in answer.problems] == ["mcp.command"]


def test_a_tool_is_presented_by_the_command_of_its_server() -> None:
    assert ADAPTER.presented(CHRONO) == Presented(ways=("the MCP server chrono serve 'a b'",), drawing=None)


def test_a_tool_is_reached_through_its_own_server() -> None:
    assert ADAPTER.access(CHRONO) == Server(command="chrono", args=("serve", "a b"))


def test_the_key_it_reads_is_described() -> None:
    assert "mcp" in str(ADAPTER.tool_schema["properties"])
