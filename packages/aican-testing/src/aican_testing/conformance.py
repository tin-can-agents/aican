import time
from collections.abc import Mapping
from itertools import pairwise
from typing import TYPE_CHECKING, ClassVar, Final, cast

import anyio
import pytest
from aican_kernel.adapter import Adapter, Context, Section
from aican_kernel.bus import Bus
from aican_kernel.events import Event, Failed, Ready, Starting, Stopped

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.launches import Environment, Launch

BRICK: Final = "conformance"
DRAIN_AFTER: Final = 30.0
FIRST_WORD_WITHIN: Final = 5.0


def context(brick: str, section: Section) -> Context:
    return Context(brick=brick, clock=time.monotonic, publish=Bus(buffer=1).publish, section=lambda: section)


def nothing_wrong(wrongs: list[str]) -> None:
    if wrongs:
        raise AssertionError("\n".join(wrongs))


def _described(field: object) -> bool:
    return isinstance(field, Mapping) and bool(cast("Mapping[str, object]", field).get("description"))


def undescribed(adapter: Adapter[object]) -> list[str]:
    properties = adapter.schema.get("properties")
    named: Mapping[str, object] = cast("Mapping[str, object]", properties) if isinstance(properties, Mapping) else {}
    return [f"the setting {name} has no description" for name, field in named.items() if not _described(field)]


def problems(adapter: Adapter[object], section: Section) -> list[str]:
    return [f"{problem.category.value}: {problem.message} ({problem.detail})" for problem in adapter.problems(section)]


async def cut_short[P](opening: AbstractAsyncContextManager[P], operation: Callable[[P], Awaitable[object]]) -> None:
    async with opening as port:
        with anyio.move_on_after(0):
            _ = await operation(port)


def not_a_probability(values: list[float]) -> list[str]:
    return [f"{value} is not a probability" for value in values if not 0.0 <= value <= 1.0]


class Recorded:
    def __init__(self) -> None:
        self.events: list[Event] = []
        self.spoke: anyio.Event = anyio.Event()

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)
        if isinstance(event, Ready | Failed):
            self.spoke.set()


type Settled = Callable[[Recorded], Awaitable[None]]


async def said_nothing(_told: Recorded) -> None:
    await anyio.lowlevel.checkpoint()


async def said_its_first_word(told: Recorded) -> None:
    with anyio.fail_after(FIRST_WORD_WITHIN):
        await told.spoke.wait()


def recording(told: Recorded, section: Section) -> Context:
    return Context(brick=BRICK, clock=time.monotonic, publish=told, section=lambda: section)


def lifecycle_published(events: list[Event]) -> list[str]:
    return [
        f"the adapter published {type(event).__name__}, which only the core publishes"
        for event in events
        if isinstance(event, Starting | Stopped)
    ]


def ready_again(events: list[Event]) -> list[str]:
    verdicts = [event for event in events if isinstance(event, Ready | Failed)]
    return [
        "the adapter said it was ready again without failing in between"
        for before, after in pairwise(verdicts)
        if isinstance(before, Ready) and isinstance(after, Ready)
    ]


def shared(first: object, second: object) -> list[str]:
    return ["two openings at once gave the same port"] if first is second and first is not None else []


def running() -> frozenset[int]:
    return frozenset(task.id for task in anyio.get_running_tasks())


def slow(took: float) -> list[str]:
    return [f"leaving the adapter took {took:.1f} s, longer than the drain delay of {DRAIN_AFTER} s"] * (
        took > DRAIN_AFTER
    )


def lingering(left: frozenset[int]) -> list[str]:
    return [f"the adapter left {len(left)} tasks behind"] * bool(left)


async def left_behind(opening: AbstractAsyncContextManager[object], settled: Awaitable[None]) -> list[str]:
    before = running()
    async with opening:
        await settled
        leaving = anyio.current_time()
    took = anyio.current_time() - leaving
    return slow(took) + lingering(running() - before)


class AdapterConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    async def test_the_adapter_publishes_neither_starting_nor_stopped(
        self, adapter: Adapter[object], section: Section, settled: Settled
    ) -> None:
        told = Recorded()
        async with adapter.opened(section, recording(told, section)):
            await settled(told)
        nothing_wrong(lifecycle_published(told.events))

    async def test_the_adapter_says_it_is_ready_once_per_return_from_a_failure(
        self, adapter: Adapter[object], section: Section, settled: Settled
    ) -> None:
        told = Recorded()
        async with adapter.opened(section, recording(told, section)):
            await settled(told)
        nothing_wrong(ready_again(told.events))

    async def test_two_openings_at_once_share_nothing(self, adapter: Adapter[object], section: Section) -> None:
        async with (
            adapter.opened(section, recording(Recorded(), section)) as first,
            adapter.opened(section, recording(Recorded(), section)) as second,
        ):
            nothing_wrong(shared(first, second))

    async def test_leaving_ends_within_the_drain_delay_and_leaves_no_task_behind(
        self, adapter: Adapter[object], section: Section, settled: Settled
    ) -> None:
        told = Recorded()
        nothing_wrong(await left_behind(adapter.opened(section, recording(told, section)), settled(told)))


def _not_programs(prefix: tuple[str, ...]) -> list[str]:
    return [f"the prefix holds {word!r}, which is not a word of a command" for word in prefix if not word.strip()]


def _not_variables(variables: Environment) -> list[str]:
    return [f"{name!r} is not the name of a variable" for name in variables if not name or "=" in name]


class LaunchConformance:
    def test_the_prefix_is_the_words_of_a_command(self, launch: Launch) -> None:
        nothing_wrong(_not_programs(launch.prefix))

    def test_the_variables_are_named_as_variables(self, launch: Launch) -> None:
        nothing_wrong(_not_variables(launch.variables({})))
