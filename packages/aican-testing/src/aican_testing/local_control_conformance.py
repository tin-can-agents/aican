from typing import TYPE_CHECKING, ClassVar, Final

import anyio
import pytest
from aican_local_control.choices import KeptOn
from aican_local_control.ports import LocalControlAdapter, Unreached

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section
    from aican_local_control.choices import TransportChoice
    from aican_local_control.ports import Refused

BRICK: Final = "local_control"


class Unasked:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def cut(self) -> None:
        self.asked.append("a cut nobody asked for")

    def pause(self) -> None:
        self.asked.append("a pause nobody asked for")

    def notify(self, sentence: str, _kind: str, /) -> Refused | None:
        self.asked.append(f"a notification nobody asked for: {sentence}")
        return None

    def resume(self) -> None:
        self.asked.append("a resume nobody asked for")

    async def choose_transport(self, name: str, /) -> TransportChoice:
        self.asked.append(f"a choice of the transport nobody asked for: {name}")
        return KeptOn(reason="nobody asked for it")


def reached(*asked: object) -> list[str]:
    return ["an order reached a bridge nobody runs" for outcome in asked if not isinstance(outcome, Unreached)]


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, LocalControlAdapter) else ["the adapter does not fill the port"]


class LocalControlConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    async def test_the_adapter_fills_its_port(self, local_control_adapter: LocalControlAdapter) -> None:
        nothing_wrong(unfilled(local_control_adapter))

    async def test_every_setting_of_the_adapter_has_a_description(
        self, local_control_adapter: LocalControlAdapter
    ) -> None:
        nothing_wrong(undescribed(local_control_adapter))

    async def test_the_settings_given_raise_no_problem(
        self, local_control_adapter: LocalControlAdapter, local_control_section: Section
    ) -> None:
        nothing_wrong(problems(local_control_adapter, local_control_section))

    async def test_serving_starts_asks_nothing_by_itself_and_can_be_stopped(
        self, local_control_adapter: LocalControlAdapter, local_control_section: Section
    ) -> None:
        orders = Unasked()
        async with (
            local_control_adapter.opened(local_control_section, context(BRICK, local_control_section)) as control,
            anyio.create_task_group() as tasks,
        ):
            await tasks.start(control.serve, orders)
            tasks.cancel_scope.cancel()
        nothing_wrong(orders.asked)

    async def test_without_a_bridge_serving_a_switch_of_the_listening_reaches_nothing(
        self, local_control_adapter: LocalControlAdapter, local_control_section: Section
    ) -> None:
        async with local_control_adapter.opened(
            local_control_section, context(BRICK, local_control_section)
        ) as control:
            paused, resumed = await control.pause_listening(), await control.resume_listening()
        nothing_wrong(reached(paused, resumed))

    async def test_without_a_bridge_serving_a_choice_of_the_transport_reaches_nothing(
        self, local_control_adapter: LocalControlAdapter, local_control_section: Section
    ) -> None:
        async with local_control_adapter.opened(
            local_control_section, context(BRICK, local_control_section)
        ) as control:
            chosen = await control.choose_transport("mumble")
        nothing_wrong(reached(chosen))
