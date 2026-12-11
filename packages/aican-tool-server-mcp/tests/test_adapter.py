import io

import anyio
import pytest
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, said_nothing
from aican_testing.tool_server_conformance import ToolServerConformance
from aican_tool_server.discovery import tool_server_adapter
from aican_tool_server_mcp.adapter import McpToolServerAdapter


class TestTheMcpToolServerConforms(ToolServerConformance, AdapterConformance):
    @pytest.fixture
    def tool_server_adapter(self) -> McpToolServerAdapter:
        return McpToolServerAdapter(stdin=anyio.wrap_file(io.StringIO()), stdout=anyio.wrap_file(io.StringIO()))

    @pytest.fixture
    def tool_server_section(self) -> Section:
        return {}

    @pytest.fixture
    def adapter(self, tool_server_adapter: McpToolServerAdapter) -> McpToolServerAdapter:
        return tool_server_adapter

    @pytest.fixture
    def section(self, tool_server_section: Section) -> Section:
        return tool_server_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


def test_the_adapter_is_found_by_the_name_mcp() -> None:
    assert isinstance(tool_server_adapter("mcp"), McpToolServerAdapter)


def test_it_is_available_everywhere() -> None:
    assert McpToolServerAdapter().available()


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [each.detail for each in McpToolServerAdapter().problems({"port": 1})] == ["port"]
