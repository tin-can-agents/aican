import pytest
from aican_echo_filter_none.adapter import NoEchoFilterAdapter
from aican_kernel.adapter import Section
from aican_testing.conformance import context
from aican_testing.echo_filter_conformance import EchoFilterConformance

pytestmark = pytest.mark.anyio

HANDED: Section = {"window": 20.0, "fewest_words": 4, "likeness": 0.75}


class TestNoEchoFilterConforms(EchoFilterConformance):
    @pytest.fixture
    def echo_filter_adapter(self) -> NoEchoFilterAdapter:
        return NoEchoFilterAdapter()

    @pytest.fixture
    def echo_filter_section(self) -> Section:
        return HANDED


async def test_words_said_by_the_bridge_are_never_taken_for_its_own() -> None:
    async with NoEchoFilterAdapter().opened(HANDED, context("echo_filter")) as unfiltered:
        unfiltered.said("go on", 1.0)
        assert not unfiltered.echoes("go on")


def test_it_is_available_everywhere() -> None:
    assert NoEchoFilterAdapter().available()


def test_a_setting_given_to_it_is_a_problem() -> None:
    assert [problem.detail for problem in NoEchoFilterAdapter().problems({"strict": True})] == ["strict"]
