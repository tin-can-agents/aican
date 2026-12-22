from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import anyio
import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.events import Event, Failed, Ready, Starting, Stopped
from aican_kernel.problems import Category, Problem
from aican_testing.conformance import (
    DRAIN_AFTER,
    AdapterConformance,
    Recorded,
    Settled,
    context,
    left_behind,
    lifecycle_published,
    not_a_probability,
    nothing_wrong,
    problems,
    ready_again,
    recording,
    said_its_first_word,
    said_nothing,
    shared,
    slow,
    undescribed,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from anyio.abc import TaskGroup


class Scripted:
    def __init__(self, schema: Schema, troubles: tuple[Problem, ...] = ()) -> None:
        self._schema: Schema = schema
        self._troubles: tuple[Problem, ...] = troubles

    @property
    def schema(self) -> Schema:
        return self._schema

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return list(self._troubles)

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[object]:
        yield object()


def test_a_check_with_nothing_wrong_passes() -> None:
    nothing_wrong([])


def test_a_check_that_finds_something_wrong_fails_and_says_what() -> None:
    with pytest.raises(AssertionError, match="first\nsecond"):
        nothing_wrong(["first", "second"])


def test_a_setting_without_a_description_is_wrong() -> None:
    schema: Schema = {"properties": {"model": {"description": "The model."}, "device": {}}}
    assert undescribed(Scripted(schema)) == ["the setting device has no description"]


def test_an_adapter_without_properties_has_no_setting_to_describe() -> None:
    assert undescribed(Scripted({})) == []


def test_the_problems_of_a_section_are_told_with_their_category_and_detail() -> None:
    troubled = Scripted({}, (Problem(category=Category.FATAL, message="no model", detail="model"),))
    assert problems(troubled, {}) == ["fatal: no model (model)"]


def test_a_value_outside_zero_and_one_is_not_a_probability() -> None:
    assert not_a_probability([0.0, 0.4, 1.0, 1.2, -0.1]) == ["1.2 is not a probability", "-0.1 is not a probability"]


def test_the_context_names_its_brick() -> None:
    assert context("end_of_turn", {}).brick == "end_of_turn"


class TestAQuietAdapterConforms(AdapterConformance):
    @pytest.fixture
    def adapter(self) -> Scripted:
        return Scripted({})

    @pytest.fixture
    def section(self) -> Section:
        return {}

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


TROUBLE = Problem(category=Category.RECOVERING, message="not yet", detail="/health")


def test_an_adapter_that_publishes_starting_or_stopped_is_found() -> None:
    events: list[Event] = [Starting(brick="voice"), Ready(brick="voice"), Stopped(brick="voice")]
    assert lifecycle_published(events) == [
        "the adapter published Starting, which only the core publishes",
        "the adapter published Stopped, which only the core publishes",
    ]


def test_an_adapter_ready_twice_in_a_row_is_found() -> None:
    events: list[Event] = [Ready(brick="voice"), Starting(brick="voice"), Ready(brick="voice")]
    assert ready_again(events) == ["the adapter said it was ready again without failing in between"]


def test_an_adapter_ready_again_after_a_failure_is_not_found_wanting() -> None:
    events: list[Event] = [Ready(brick="voice"), Failed(brick="voice", problem=TROUBLE), Ready(brick="voice")]
    assert ready_again(events) == []


def test_two_openings_that_give_the_same_port_are_found() -> None:
    port = object()
    assert shared(port, port) == ["two openings at once gave the same port"]


def test_two_openings_that_give_no_port_are_not_found_wanting() -> None:
    assert shared(None, None) == []


def test_two_openings_that_give_two_ports_are_not_found_wanting() -> None:
    assert shared(object(), object()) == []


@pytest.mark.anyio
async def test_events_recorded_are_kept_in_order() -> None:
    told = Recorded()
    await recording(told, {}).publish(Ready(brick="voice"))
    await told(Stopped(brick="voice"))
    assert told.events == [Ready(brick="voice"), Stopped(brick="voice")]


@pytest.mark.anyio
async def test_an_adapter_that_said_it_is_ready_has_said_its_first_word() -> None:
    told = Recorded()
    await told(Ready(brick="voice"))
    await said_its_first_word(told)


@pytest.mark.anyio
async def test_an_adapter_that_said_only_starting_has_not_said_its_first_word() -> None:
    told = Recorded()
    await told(Starting(brick="voice"))
    assert not told.spoke.is_set()


def test_a_leaving_longer_than_the_drain_delay_is_found() -> None:
    assert slow(DRAIN_AFTER + 1.0) == [
        f"leaving the adapter took {DRAIN_AFTER + 1.0:.1f} s, longer than the drain delay of {DRAIN_AFTER} s"
    ]


def test_a_leaving_within_the_drain_delay_is_not_found_wanting() -> None:
    assert slow(DRAIN_AFTER) == []


@asynccontextmanager
async def leaving_a_task(tasks: TaskGroup) -> AsyncGenerator[object]:
    _ = tasks.start_soon(anyio.sleep_forever)
    yield object()


@pytest.mark.anyio
async def test_a_task_an_adapter_leaves_running_is_found() -> None:
    wrongs: list[str] = []
    async with anyio.create_task_group() as tasks:
        wrongs = await left_behind(leaving_a_task(tasks), said_nothing(Recorded()))
        tasks.cancel_scope.cancel()
    assert wrongs == ["the adapter left 1 tasks behind"]


@pytest.mark.anyio
async def test_an_adapter_that_leaves_in_time_and_cleanly_is_not_found_wanting() -> None:
    told = Recorded()
    assert await left_behind(Scripted({}).opened({}, recording(told, {})), said_nothing(told)) == []
