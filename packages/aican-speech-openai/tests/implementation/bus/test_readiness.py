from dataclasses import dataclass, field

import pytest
from aican_kernel.events import Event, Failed, Ready
from aican_kernel.problems import Category
from aican_speech_openai.implementation.bus.readiness import NOT_STARTED, Announcer

pytestmark = pytest.mark.anyio


@dataclass
class Published:
    events: list[Event] = field(default_factory=list[Event])

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)


def told_by(published: Published) -> list[str]:
    return [type(event).__name__ for event in published.events]


async def test_a_success_is_published_as_the_brick_being_ready() -> None:
    published = Published()
    await Announcer("speech", published).succeeded()
    assert published.events == [Ready(brick="speech")]


async def test_a_failure_is_published_as_a_problem_the_brick_recovers_from() -> None:
    published = Published()
    await Announcer("speech", published).failed("the speech server does not answer yet", "/health")
    failed = published.events[0]
    assert isinstance(failed, Failed)
    assert (failed.brick, failed.problem.category, failed.problem.detail) == ("speech", Category.RECOVERING, "/health")


async def test_a_failure_after_a_failure_is_not_published_again() -> None:
    published = Published()
    announcer = Announcer("speech", published)
    await announcer.failed("down", "first")
    await announcer.failed("down", "second")
    assert told_by(published) == ["Failed"]


async def test_a_success_after_a_success_is_not_published_again() -> None:
    published = Published()
    announcer = Announcer("speech", published)
    await announcer.succeeded()
    await announcer.succeeded()
    assert told_by(published) == ["Ready"]


async def test_a_success_after_a_failure_is_published() -> None:
    published = Published()
    announcer = Announcer("speech", published)
    await announcer.failed("down", "first")
    await announcer.succeeded()
    assert told_by(published) == ["Failed", "Ready"]


async def test_a_server_that_could_not_start_is_published_with_its_reason() -> None:
    published = Published()
    await Announcer("speech", published).not_started("not installed")
    failed = published.events[0]
    assert isinstance(failed, Failed)
    assert (failed.problem.category, failed.problem.message, failed.problem.detail) == (
        Category.COULD_NOT_START,
        NOT_STARTED,
        "not installed",
    )


async def test_a_server_that_could_not_start_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    await Announcer("speech", Published()).not_started("not installed")
    assert f"{NOT_STARTED}: not installed" in caplog.text
