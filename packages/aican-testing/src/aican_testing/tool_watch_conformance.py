from typing import TYPE_CHECKING, ClassVar, Final

import anyio
import pytest
from aican_tool_watch.ports import ToolWatchAdapter

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section
    from aican_tool_watch.ports import Activity, Read

BRICK: Final = "tool_watch"


class Nothing:
    def __init__(self) -> None:
        self.told: list[str] = []

    def destinations(self) -> tuple[str, ...]:
        return ()

    def activities(self) -> tuple[Activity, ...]:
        return ()

    def watches(self, _name: str, /) -> bool:
        return False

    def owner_changed(self, name: str, _owner: str, /, *, fresh: bool) -> tuple[Read, ...]:
        self.told.append(f"a tool nobody watches: {name}, fresh {fresh}")
        return ()

    def status_read(self, name: str, _status: str, /, *, fresh: bool) -> None:
        self.told.append(f"a status nobody asked for: {name}, fresh {fresh}")

    def status_changed(self, owner: str, _path: str, _interface: str, _status: str, /) -> None:
        self.told.append(f"a change nobody asked for: {owner}")


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, ToolWatchAdapter) else ["the adapter does not fill the port"]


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

    async def test_watching_no_tool_starts_tells_nothing_and_can_be_stopped(
        self, tool_watch_adapter: ToolWatchAdapter, tool_watch_section: Section
    ) -> None:
        watching = Nothing()
        async with (
            tool_watch_adapter.opened(tool_watch_section, context(BRICK)) as watch,
            anyio.create_task_group() as tasks,
        ):
            await tasks.start(watch.serve, watching)
            tasks.cancel_scope.cancel()
        nothing_wrong(watching.told)
