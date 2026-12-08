from collections.abc import Callable
from typing import Final

import pytest
from aican_kernel.adapter import Context, Section
from aican_kernel.events import Event, Failed
from aican_kernel.problems import Category
from aican_testing.transport_conformance import TransportConformance, context
from aican_transport_pipewire.adapter import PipeWireTransportAdapter

SECTION: Final[Section] = {"capture": "aican-test-sink", "playback": "aican-test-sink"}


@pytest.mark.usefixtures("pipewire")
class TestThePipeWireTransportConforms(TransportConformance):
    @pytest.fixture
    def transport_adapter(self) -> PipeWireTransportAdapter:
        return PipeWireTransportAdapter()

    @pytest.fixture
    def transport_section(self) -> Section:
        return SECTION


def jackd() -> str:
    return "1.9.21"


def nothing_installed() -> None:
    return None


def recording(events: list[Event]) -> Context:
    async def publish(event: Event) -> None:
        events.append(event)

    return Context(brick="transport", clock=context().clock, publish=publish)


@pytest.mark.parametrize("version", [jackd, nothing_installed])
def test_without_pipewires_jack_interface_the_transport_could_not_start(version: Callable[[], str | None]) -> None:
    problems = PipeWireTransportAdapter(version=version).problems({})
    assert [(problem.category, "pipewire-jack" in problem.message) for problem in problems] == [
        (Category.COULD_NOT_START, True)
    ]


def test_without_pipewires_jack_interface_the_adapter_is_not_available() -> None:
    assert not PipeWireTransportAdapter(version=jackd).available()


def test_with_pipewires_jack_interface_the_adapter_is_available() -> None:
    assert PipeWireTransportAdapter().available()


def test_a_wrong_setting_is_a_problem_that_names_it() -> None:
    assert [problem.detail for problem in PipeWireTransportAdapter().problems({"buffer": 15})] == ["buffer"]


@pytest.mark.anyio
async def test_opening_without_pipewires_jack_interface_says_it_could_not_start() -> None:
    events: list[Event] = []
    with pytest.raises(OSError, match="pipewire-jack"):
        async with PipeWireTransportAdapter(version=jackd).opened({}, recording(events)):
            pass
    assert [event.problem.category for event in events if isinstance(event, Failed)] == [Category.COULD_NOT_START]
