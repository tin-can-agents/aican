from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import override

import anyio
import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_local_control.choices import AlreadyOn, TransportChoice
from aican_local_control.ports import LocalControl, LocalControlAdapter, Orders, Unreached
from aican_testing.local_control_conformance import LocalControlConformance, Unasked, reached, unfilled
from anyio.abc import TaskStatus


class Silent:
    async def serve(self, _orders: Orders, /, *, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED) -> None:
        task_status.started()

    async def pause_listening(self) -> Unreached | None:
        return Unreached(reason="no bridge runs")

    async def resume_listening(self) -> Unreached | None:
        return Unreached(reason="no bridge runs")

    async def choose_transport(self, _name: str, /) -> TransportChoice | Unreached:
        return Unreached(reason="no bridge runs")


class FakeAdapter(LocalControlAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return {"properties": {}}

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[LocalControl]:
        yield Silent()


class TestFakeConforms(LocalControlConformance):
    @pytest.fixture
    def local_control_adapter(self) -> FakeAdapter:
        return FakeAdapter()

    @pytest.fixture
    def local_control_section(self) -> Section:
        return {}


def test_an_adapter_of_no_port_does_not_fill_it() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]


async def unasked_orders() -> list[str]:
    orders = Unasked()
    orders.cut()
    orders.pause()
    _ = orders.notify("Tea.", "timer")
    orders.resume()
    _ = await orders.choose_transport("pipewire")
    return orders.asked


@pytest.mark.anyio
async def test_what_nobody_asked_for_is_told() -> None:
    assert await unasked_orders() == [
        "a cut nobody asked for",
        "a pause nobody asked for",
        "a notification nobody asked for: Tea.",
        "a resume nobody asked for",
        "a choice of the transport nobody asked for: pipewire",
    ]


def test_an_order_that_reaches_a_bridge_nobody_runs_is_told() -> None:
    assert reached(None) == ["an order reached a bridge nobody runs"]


def test_a_choice_of_the_transport_that_reaches_a_bridge_nobody_runs_is_told() -> None:
    assert reached(AlreadyOn(transport="mumble")) == ["an order reached a bridge nobody runs"]
