from dataclasses import dataclass, field
from typing import Final

import pytest

from aican.features.control.abilities.serve_tools.domain.one_instance import Presence
from aican.features.control.abilities.serve_tools.domain.ports import NoOpening
from aican.features.control.abilities.serve_tools.implementation.one_instance import OneInstance
from aican.features.control.domain.calls import Action
from aican.features.control.domain.ports import Done, Failed, Outcome

pytestmark = pytest.mark.anyio

NAME: Final = "the player"
STRAY: Final = "the player 2"
FIP: Final = "https://radio.example/fip"
ACTIONS: Final[tuple[Action, ...]] = ({"opens": "anything"},)
FREE: Final = Presence(name=NAME, running=False, strays=())
RUNNING: Final = Presence(name=NAME, running=True, strays=())


@dataclass(slots=True, kw_only=True)
class FakeApplication:
    present: Presence | Failed
    claim: Outcome = field(default_factory=lambda: Done(value=None))
    opening: Outcome | NoOpening = field(default_factory=lambda: Done(value=None))
    asked: list[object] = field(default_factory=list[object])

    async def presence(self, actions: tuple[Action, ...], /) -> Presence | Failed:
        self.asked.append(("presence", actions))
        return self.present

    async def taken(self, name: str, /) -> Outcome:
        self.asked.append(("taken", name))
        return self.claim

    async def open_targets(self, actions: tuple[Action, ...], targets: tuple[str, ...], /) -> Outcome | NoOpening:
        self.asked.append(("open", actions, targets))
        return self.opening


@dataclass(slots=True, kw_only=True)
class FakeStart:
    outcome: Outcome = field(default_factory=lambda: Done(value=None))
    started: int = 0

    async def __call__(self) -> Outcome:
        self.started += 1
        return self.outcome


async def launched(application: FakeApplication, start: FakeStart, *targets: str) -> Outcome:
    return await OneInstance(alias="vlc", actions=ACTIONS, application=application).launch(targets, start)


async def test_a_tool_that_does_not_run_is_started() -> None:
    start = FakeStart()
    _ = await launched(FakeApplication(present=FREE), start, FIP)
    assert start.started == 1


async def test_a_started_tool_is_done_once_it_can_be_driven() -> None:
    application = FakeApplication(present=FREE)
    assert await launched(application, FakeStart(), FIP) == Done(value=None)
    assert application.asked == [("presence", ACTIONS), ("taken", NAME)]


async def test_a_started_tool_that_cannot_be_driven_fails() -> None:
    application = FakeApplication(present=FREE, claim=Failed(reason="not taken"))
    assert await launched(application, FakeStart(), FIP) == Failed(reason="not taken")


async def test_a_start_that_fails_is_not_waited_for() -> None:
    application = FakeApplication(present=FREE)
    outcome = await launched(application, FakeStart(outcome=Failed(reason="cvlc is not installed")), FIP)
    assert (outcome, application.asked) == (Failed(reason="cvlc is not installed"), [("presence", ACTIONS)])


async def test_a_tool_that_cannot_be_looked_for_is_not_started() -> None:
    start = FakeStart()
    outcome = await launched(FakeApplication(present=Failed(reason="unreachable")), start, FIP)
    assert (outcome, start.started) == (Failed(reason="unreachable"), 0)


async def test_a_running_tool_is_not_started_again() -> None:
    start = FakeStart()
    _ = await launched(FakeApplication(present=RUNNING), start, FIP)
    assert start.started == 0


async def test_a_running_tool_opens_the_targets() -> None:
    application = FakeApplication(present=RUNNING)
    outcome = await launched(application, FakeStart(), FIP)
    assert (outcome, application.asked[-1]) == (
        Done(value=f"vlc already runs under {NAME}: opened {FIP} in it, nothing started"),
        ("open", ACTIONS, (FIP,)),
    )


async def test_an_opening_the_tool_refuses_gives_its_reason() -> None:
    application = FakeApplication(present=RUNNING, opening=Failed(reason="bad address"))
    assert await launched(application, FakeStart(), FIP) == Failed(reason="bad address")


async def test_a_running_tool_that_opens_nothing_leaves_the_targets() -> None:
    application = FakeApplication(present=RUNNING, opening=NoOpening())
    assert await launched(application, FakeStart(), FIP) == Failed(
        reason=f"vlc already runs under {NAME} and none of its accepted commands opens {FIP}: nothing started"
    )


async def test_a_running_tool_launched_without_targets_already_runs() -> None:
    assert await launched(FakeApplication(present=RUNNING), FakeStart()) == Done(
        value=f"vlc already runs under {NAME}: nothing started"
    )


async def test_a_stray_instance_is_told() -> None:
    application = FakeApplication(present=Presence(name=NAME, running=False, strays=(STRAY,)))
    assert await launched(application, FakeStart(), FIP) == Done(
        value=f"done; also running under {STRAY}, which the bridge does not drive"
    )
