import pytest
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, said_nothing
from aican_testing.tool_description_conformance import ToolDescriptionConformance
from aican_tool_description.discovery import tool_description_adapter
from aican_tool_description_argcomplete.adapter import ArgcompleteToolDescriptionAdapter


class TestTheArgcompleteToolDescriptionConforms(ToolDescriptionConformance, AdapterConformance):
    @pytest.fixture
    def tool_description_adapter(self) -> ArgcompleteToolDescriptionAdapter:
        return ArgcompleteToolDescriptionAdapter()

    @pytest.fixture
    def tool_description_section(self) -> Section:
        return {"timeout": 5.0}

    @pytest.fixture
    def adapter(self, tool_description_adapter: ArgcompleteToolDescriptionAdapter) -> ArgcompleteToolDescriptionAdapter:
        return tool_description_adapter

    @pytest.fixture
    def section(self, tool_description_section: Section) -> Section:
        return tool_description_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


def test_the_adapter_is_found_by_the_name_argcomplete() -> None:
    assert isinstance(tool_description_adapter("argcomplete"), ArgcompleteToolDescriptionAdapter)


def test_it_is_available_everywhere() -> None:
    assert ArgcompleteToolDescriptionAdapter().available()


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [each.detail for each in ArgcompleteToolDescriptionAdapter().problems({"volume": 1})] == ["volume"]


@pytest.mark.parametrize("timeout", [0, -1.0, "soon"])
def test_a_timeout_that_is_no_duration_is_refused(timeout: object) -> None:
    assert [each.detail for each in ArgcompleteToolDescriptionAdapter().problems({"timeout": timeout})] == ["timeout"]


@pytest.mark.parametrize("depth", [0, 4])
def test_a_depth_beyond_what_is_asked_for_is_refused(depth: int) -> None:
    assert [each.detail for each in ArgcompleteToolDescriptionAdapter().problems({"depth": depth})] == ["depth"]


def test_it_reads_no_key_of_a_tool() -> None:
    assert ArgcompleteToolDescriptionAdapter().declared({}) == {}
