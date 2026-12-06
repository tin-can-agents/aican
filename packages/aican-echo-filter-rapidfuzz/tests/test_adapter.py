import pytest
from aican_echo_filter_rapidfuzz.adapter import RapidfuzzEchoFilterAdapter
from aican_kernel.adapter import Section
from aican_testing.conformance import context
from aican_testing.echo_filter_conformance import EchoFilterConformance

pytestmark = pytest.mark.anyio

HANDED: Section = {"window": 20.0, "fewest_words": 4, "likeness": 0.75}


class TestRapidfuzzConforms(EchoFilterConformance):
    @pytest.fixture
    def echo_filter_adapter(self) -> RapidfuzzEchoFilterAdapter:
        return RapidfuzzEchoFilterAdapter()

    @pytest.fixture
    def echo_filter_section(self) -> Section:
        return HANDED


async def test_a_sentence_said_just_now_and_heard_back_is_an_echo() -> None:
    async with RapidfuzzEchoFilterAdapter().opened(HANDED, context("echo_filter")) as echo_filter:
        echo_filter.said("looking in your notes", context("echo_filter").clock())
        assert echo_filter.echoes("looking in your notes")


def test_it_is_available_everywhere() -> None:
    assert RapidfuzzEchoFilterAdapter().available()


def test_a_setting_given_to_it_is_a_problem() -> None:
    assert [problem.detail for problem in RapidfuzzEchoFilterAdapter().problems({"threshold": 1})] == ["threshold"]
