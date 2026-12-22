import shutil
import time
from collections.abc import Awaitable, Callable
from contextlib import aclosing
from functools import partial
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_kernel.adapter import Context, Section
from aican_kernel.events import Event, Failed, Ready
from aican_kernel.launches import Launch
from aican_kernel.problems import Category
from aican_testing.conformance import AdapterConformance, LaunchConformance, Settled, said_nothing
from aican_testing.transport_conformance import TransportConformance, context
from aican_transport.ports import Transport
from aican_transport.received import Frame, Received
from aican_transport_pipewire.adapter import LAUNCH, PipeWireTransportAdapter

SECTION: Final[Section] = {"capture": "aican-test-sink", "playback": "aican-test-sink"}


@pytest.mark.usefixtures("pipewire")
class TestThePipeWireTransportConforms(TransportConformance, AdapterConformance):
    @pytest.fixture
    def transport_adapter(self) -> PipeWireTransportAdapter:
        return PipeWireTransportAdapter()

    @pytest.fixture
    def transport_section(self) -> Section:
        return SECTION

    @pytest.fixture
    def adapter(self, transport_adapter: PipeWireTransportAdapter) -> PipeWireTransportAdapter:
        return transport_adapter

    @pytest.fixture
    def section(self, transport_section: Section) -> Section:
        return transport_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


class TestThePipeWireLaunchConforms(LaunchConformance):
    @pytest.fixture
    def launch(self) -> Launch:
        return LAUNCH


def jackd() -> str:
    return "1.9.21"


def nothing_installed() -> None:
    return None


def recording(events: list[Event]) -> Context:
    async def publish(event: Event) -> None:
        events.append(event)

    return Context(brick="transport", clock=context({}).clock, publish=publish, section=dict)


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


def test_the_bridge_is_launched_through_pw_jack() -> None:
    assert LAUNCH.prefix == ("pw-jack",)


def test_a_wrong_setting_is_a_problem_that_names_it() -> None:
    assert [problem.detail for problem in PipeWireTransportAdapter().problems({"buffer": 15})] == ["buffer"]


@pytest.mark.anyio
async def test_opening_without_pipewires_jack_interface_says_it_could_not_start() -> None:
    events: list[Event] = []
    with pytest.raises(OSError, match="pipewire-jack"):
        async with PipeWireTransportAdapter(version=jackd).opened({}, recording(events)):
            pass
    assert [event.problem.category for event in events if isinstance(event, Failed)] == [Category.COULD_NOT_START]


class Told:
    def __init__(self) -> None:
        self.events: list[Event] = []
        self.published: anyio.Event = anyio.Event()

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)
        self.published.set()

    def context(self) -> Context:
        return Context(brick="transport", clock=time.monotonic, publish=self, section=dict)

    def said(self) -> list[Category | str]:
        return [
            event.problem.category if isinstance(event, Failed) else type(event).__name__
            for event in self.events
            if isinstance(event, Failed | Ready)
        ]


def loud(size: int, _due: float) -> bytes:
    return (b"\x00\x20" * size)[:size]


def is_sound(item: Received) -> bool:
    return isinstance(item, Frame) and any(item.pcm)


async def told_times(told: Told, count: int) -> None:
    with anyio.fail_after(10):
        while len(told.said()) < count:
            told.published = anyio.Event()
            await told.published.wait()


async def silent_then_heard(transport: Transport, change: Callable[[], Awaitable[None]]) -> bool:
    with anyio.fail_after(10):
        async with aclosing(transport.carry(loud)) as received:
            before = [await anext(received) for _ in range(8)]
            await change()
            while not is_sound(await anext(received)):
                pass
    return any(is_sound(item) for item in before)


@pytest.mark.usefixtures("pipewire")
@pytest.mark.anyio
async def test_a_playback_left_unnamed_follows_the_default_sink(
    create: Callable[[str], Awaitable[None]], choose: Callable[[str, str], Awaitable[None]]
) -> None:
    await create("aican-test-late")
    await choose("sink", "aican-test-sink")
    async with PipeWireTransportAdapter().opened(
        {"capture": "aican-test-late"}, context({"capture": "aican-test-late"})
    ) as transport:
        await choose("source", "aican-test-aec-source")
        assert not await silent_then_heard(transport, partial(choose, "sink", "aican-test-late"))


@pytest.mark.usefixtures("pipewire")
@pytest.mark.anyio
async def test_a_capture_left_unnamed_follows_the_default_source(
    choose: Callable[[str, str], Awaitable[None]], forget: Callable[[str], Awaitable[None]]
) -> None:
    told = Told()
    async with PipeWireTransportAdapter().opened({"playback": "aican-test-sink"}, told.context()):
        await choose("source", "aican-test-aec-source")
        await told_times(told, 2)
        await forget("source")
        await told_times(told, 3)
    assert told.said() == [Category.RECOVERING, "Ready", Category.RECOVERING]


@pytest.mark.usefixtures("pipewire")
@pytest.mark.anyio
async def test_defaults_that_cannot_be_followed_are_told(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "setpriv").symlink_to(shutil.which("setpriv") or "")
    monkeypatch.setenv("PATH", str(tmp_path))
    told = Told()
    async with PipeWireTransportAdapter().opened({}, told.context()):
        await told_times(told, 3)
    assert [event.problem.message for event in told.events if isinstance(event, Failed)][-1] == (
        "the default devices are no longer followed"
    )
