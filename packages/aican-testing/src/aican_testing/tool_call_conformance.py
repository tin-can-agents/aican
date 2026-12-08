from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_tool_call.ports import Failed, Method, Property, ToolCallAdapter

from aican_testing.conformance import context, cut_short, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section
    from aican_tool_call.ports import Outcome

BRICK: Final = "tool_calls"
NOBODY: Final = "org.example.Nobody"
METHOD: Final = Method(
    destination=NOBODY, path="/org/example", interface=NOBODY, member="Ping", signature="", returns=""
)
PROPERTY: Final = Property(destination=NOBODY, path="/org/example", interface=NOBODY, name="Volume", signature="d")


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, ToolCallAdapter) else ["the adapter does not fill the port"]


def unrefused(outcomes: tuple[Outcome, ...]) -> list[str]:
    return [
        f"a call to an application that is not there is not told as failed: {outcome}"
        for outcome in outcomes
        if not isinstance(outcome, Failed)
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

    async def test_calling_what_is_not_there_is_told_as_a_value(
        self, tool_call_adapter: ToolCallAdapter, tool_call_section: Section
    ) -> None:
        async with tool_call_adapter.opened(tool_call_section, context(BRICK)) as calls:
            nothing_wrong(
                unrefused((await calls.call(METHOD, ()), await calls.read(PROPERTY), await calls.write(PROPERTY, 1.0)))
            )

    async def test_an_adapter_whose_call_is_cut_short_still_closes(
        self, tool_call_adapter: ToolCallAdapter, tool_call_section: Section
    ) -> None:
        await cut_short(
            tool_call_adapter.opened(tool_call_section, context(BRICK)), lambda calls: calls.call(METHOD, ())
        )
