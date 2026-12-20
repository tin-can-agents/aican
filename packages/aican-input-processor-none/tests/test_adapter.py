import pytest
from aican_input_processor_none.adapter import NoInputProcessorAdapter
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.input_processor_conformance import InputProcessorConformance

pytestmark = pytest.mark.anyio

NOTHING: Section = {}


class TestNoInputProcessorConforms(InputProcessorConformance, AdapterConformance):
    @pytest.fixture
    def input_processor_adapter(self) -> NoInputProcessorAdapter:
        return NoInputProcessorAdapter()

    @pytest.fixture
    def input_processor_section(self) -> Section:
        return NOTHING

    @pytest.fixture
    def adapter(self, input_processor_adapter: NoInputProcessorAdapter) -> NoInputProcessorAdapter:
        return input_processor_adapter

    @pytest.fixture
    def section(self, input_processor_section: Section) -> Section:
        return input_processor_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


async def test_it_plugs_nothing_in() -> None:
    async with NoInputProcessorAdapter().opened(NOTHING, context("input_processing", NOTHING)) as processor:
        assert processor is None


def test_it_is_available_everywhere() -> None:
    assert NoInputProcessorAdapter().available()


def test_a_setting_given_to_it_is_a_problem() -> None:
    assert [problem.detail for problem in NoInputProcessorAdapter().problems({"stream_delay": 0.1})] == ["stream_delay"]
