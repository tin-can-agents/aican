from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_tool_call.ports import Call, Failed, ToolCallAdapter

from aican_testing.conformance import context, cut_short, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section
    from aican_tool_call.ports import Outcome

BRICK: Final = "tool_calls"
UNKNOWN: Final = Call(action={"kind": "nothing-any-adapter-runs"}, parameters={}, arguments={}, instance=None)


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, ToolCallAdapter) else ["the adapter does not fill the port"]


def unrefused(outcome: Outcome) -> list[str]:
    return (
        [] if isinstance(outcome, Failed) else [f"a command the adapter does not run is not told as failed: {outcome}"]
    )


def claimed(adapter: ToolCallAdapter) -> list[str]:
    return ["the adapter says it runs a command of no known kind"] * adapter.runs(UNKNOWN.action)


def unnamed(adapter: ToolCallAdapter) -> list[str]:
    return [
        f"an order of the standard {standard.prefix} runs no command"
        for standard in adapter.standards
        for order in standard.orders
        if not order.command
    ]


class ToolCallConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    async def test_the_adapter_fills_its_port(self, tool_call_adapter: ToolCallAdapter) -> None:
        nothing_wrong(unfilled(tool_call_adapter))

    async def test_every_setting_of_the_adapter_has_a_description(self, tool_call_adapter: ToolCallAdapter) -> None:
        nothing_wrong(undescribed(tool_call_adapter))

    async def test_the_settings_given_raise_no_problem(
        self, tool_call_adapter: ToolCallAdapter, tool_call_section: Section
    ) -> None:
        nothing_wrong(problems(tool_call_adapter, tool_call_section))

    async def test_a_command_of_no_known_kind_is_not_run(self, tool_call_adapter: ToolCallAdapter) -> None:
        nothing_wrong(claimed(tool_call_adapter))

    async def test_every_order_of_a_standard_names_its_command(self, tool_call_adapter: ToolCallAdapter) -> None:
        nothing_wrong(unnamed(tool_call_adapter))

    async def test_a_command_that_cannot_run_is_told_as_a_value(
        self, tool_call_adapter: ToolCallAdapter, tool_call_section: Section
    ) -> None:
        async with tool_call_adapter.opened(tool_call_section, context(BRICK, tool_call_section)) as calls:
            nothing_wrong(unrefused(await calls.call(UNKNOWN)))

    async def test_an_adapter_whose_call_is_cut_short_still_closes(
        self, tool_call_adapter: ToolCallAdapter, tool_call_section: Section
    ) -> None:
        await cut_short(
            tool_call_adapter.opened(tool_call_section, context(BRICK, tool_call_section)),
            lambda calls: calls.call(UNKNOWN),
        )
