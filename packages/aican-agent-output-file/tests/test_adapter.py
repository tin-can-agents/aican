from pathlib import Path

import anyio
import pytest
from aican_agent_output_file.adapter import FileAgentOutputAdapter
from aican_kernel.adapter import Section
from aican_testing.agent_output_conformance import AgentOutputConformance, ScriptedFeed
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing

pytestmark = pytest.mark.anyio


class TestFileOutputConforms(AgentOutputConformance, AdapterConformance):
    @pytest.fixture
    def agent_output_adapter(self) -> FileAgentOutputAdapter:
        return FileAgentOutputAdapter()

    @pytest.fixture
    def agent_output_section(self, tmp_path: Path) -> Section:
        return {"path": str(tmp_path / "output")}

    @pytest.fixture
    def adapter(self, agent_output_adapter: FileAgentOutputAdapter) -> FileAgentOutputAdapter:
        return agent_output_adapter

    @pytest.fixture
    def section(self, agent_output_section: Section) -> Section:
        return agent_output_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


async def test_what_comes_is_appended_to_the_file_of_the_settings(tmp_path: Path) -> None:
    section = {"path": str(tmp_path / "said")}
    async with FileAgentOutputAdapter().opened(section, context("agent_output", section)) as output:
        await output.follow(ScriptedFeed(past=("one",), coming=("two",)))
    assert await anyio.Path(tmp_path / "said").read_text(encoding="utf-8") == "two\n"


def test_a_file_must_be_named() -> None:
    assert [problem.detail for problem in FileAgentOutputAdapter().problems({})] == ["path"]


def test_it_is_available_everywhere() -> None:
    assert FileAgentOutputAdapter().available()
