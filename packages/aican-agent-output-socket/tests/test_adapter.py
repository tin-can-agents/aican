from pathlib import Path

import pytest
from aican_agent_output_socket.adapter import SocketAgentOutputAdapter
from aican_kernel.adapter import Section
from aican_testing.agent_output_conformance import AgentOutputConformance
from aican_testing.conformance import AdapterConformance, Settled, said_nothing

pytestmark = pytest.mark.anyio


class TestSocketOutputConforms(AgentOutputConformance, AdapterConformance):
    @pytest.fixture
    def agent_output_adapter(self) -> SocketAgentOutputAdapter:
        return SocketAgentOutputAdapter()

    @pytest.fixture
    def agent_output_section(self, tmp_path: Path) -> Section:
        return {"path": str(tmp_path / "said.sock")}

    @pytest.fixture
    def adapter(self, agent_output_adapter: SocketAgentOutputAdapter) -> SocketAgentOutputAdapter:
        return agent_output_adapter

    @pytest.fixture
    def section(self, agent_output_section: Section) -> Section:
        return agent_output_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


def test_an_unknown_setting_is_a_problem() -> None:
    assert [problem.detail for problem in SocketAgentOutputAdapter().problems({"port": 1})] == ["port"]


def test_it_is_available_everywhere() -> None:
    assert SocketAgentOutputAdapter().available()
