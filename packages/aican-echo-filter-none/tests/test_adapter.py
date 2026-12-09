import pytest
from aican_echo_filter_none.adapter import NoEchoFilterAdapter
from aican_echo_filter_none.domain.unfiltered import Unfiltered
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.echo_filter_conformance import EchoFilterConformance

pytestmark = pytest.mark.anyio

HANDED: Section = {"window": 20.0, "fewest_words": 4, "likeness": 0.75}


class TestNoEchoFilterConforms(EchoFilterConformance, AdapterConformance):
    @pytest.fixture
    def echo_filter_adapter(self) -> NoEchoFilterAdapter:
        return NoEchoFilterAdapter()

    @pytest.fixture
    def echo_filter_section(self) -> Section:
        return HANDED

    @pytest.fixture
    def adapter(self, echo_filter_adapter: NoEchoFilterAdapter) -> NoEchoFilterAdapter:
        return echo_filter_adapter

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing

    @pytest.fixture
    def section(self, echo_filter_section: Section) -> Section:
        return echo_filter_section


async def test_the_filter_opened_lets_every_transcript_through() -> None:
    async with NoEchoFilterAdapter().opened(HANDED, context("echo_filter")) as unfiltered:
        assert isinstance(unfiltered, Unfiltered)


def test_it_is_available_everywhere() -> None:
    assert NoEchoFilterAdapter().available()


def test_a_setting_given_to_it_is_a_problem() -> None:
    assert [problem.detail for problem in NoEchoFilterAdapter().problems({"strict": True})] == ["strict"]
