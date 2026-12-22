from typing import TYPE_CHECKING, ClassVar, Final

import anyio
import pytest
from aican_tool_watch.ports import ToolWatchAdapter
from aican_tool_watch.tools import Tool

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section

BRICK: Final = "tool_watch"


BARE: Final = Tool(alias="bare", actions=())


class Nothing:
    def __init__(self) -> None:
        self.told: list[str] = []

    def appeared(self, alias: str, name: str, /, *, declared: bool) -> None:
        self.told.append(f"a tool nobody watches: {alias} as {name}, declared {declared}")

    def left(self, name: str, /) -> None:
        self.told.append(f"a tool nobody watches left: {name}")

    def played(self, name: str, /, *, active: bool, fresh: bool) -> None:
        self.told.append(f"a status nobody asked for: {name}, active {active}, fresh {fresh}")


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, ToolWatchAdapter) else ["the adapter does not fill the port"]


def claimed(adapter: ToolWatchAdapter) -> list[str]:
    return ["the adapter says it watches a tool with no command"] * adapter.watches(BARE)


class ToolWatchConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    async def test_the_adapter_fills_its_port(self, tool_watch_adapter: ToolWatchAdapter) -> None:
        nothing_wrong(unfilled(tool_watch_adapter))

    async def test_every_setting_of_the_adapter_has_a_description(self, tool_watch_adapter: ToolWatchAdapter) -> None:
        nothing_wrong(undescribed(tool_watch_adapter))

    async def test_the_settings_given_raise_no_problem(
        self, tool_watch_adapter: ToolWatchAdapter, tool_watch_section: Section
    ) -> None:
        nothing_wrong(problems(tool_watch_adapter, tool_watch_section))

    async def test_a_tool_with_no_command_is_not_watched(self, tool_watch_adapter: ToolWatchAdapter) -> None:
        nothing_wrong(claimed(tool_watch_adapter))

    async def test_watching_no_tool_starts_tells_nothing_and_can_be_stopped(
        self, tool_watch_adapter: ToolWatchAdapter, tool_watch_section: Section
    ) -> None:
        watching = Nothing()
        async with (
            tool_watch_adapter.opened(tool_watch_section, context(BRICK, tool_watch_section)) as watch,
            anyio.create_task_group() as tasks,
        ):
            await tasks.start(watch.serve, (), watching)
            tasks.cancel_scope.cancel()
        nothing_wrong(watching.told)
