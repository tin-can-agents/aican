import pytest
from aican_input_processor_none.adapter import NoInputProcessorAdapter
from aican_kernel.adapter import Section
from aican_testing.conformance import context
from aican_testing.input_processor_conformance import InputProcessorConformance

pytestmark = pytest.mark.anyio

NOTHING: Section = {}


class TestNoInputProcessorConforms(InputProcessorConformance):
    @pytest.fixture
    def input_processor_adapter(self) -> NoInputProcessorAdapter:
        return NoInputProcessorAdapter()

    @pytest.fixture
    def input_processor_section(self) -> Section:
        return NOTHING


async def test_it_plugs_nothing_in() -> None:
    async with NoInputProcessorAdapter().opened(NOTHING, context("input_processing")) as processor:
        assert processor is None


def test_it_is_available_everywhere() -> None:
    assert NoInputProcessorAdapter().available()


def test_a_setting_given_to_it_is_a_problem() -> None:
    assert [problem.detail for problem in NoInputProcessorAdapter().problems({"stream_delay": 0.1})] == ["stream_delay"]
