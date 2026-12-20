from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, assert_never

from aican_tool_launch import ports, targets
from aican_tool_launch.discovery import tool_launch_adapter

from aican.entrypoints.adapters import adapter_named, context_of, table_of
from aican.entrypoints.lifecycle import published
from aican.features.control.abilities.serve_tools.domain.ports import Refused
from aican.features.control.domain.ports import Done, Failed

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Iterable, Mapping

    from aican_kernel.adapter import Publish
    from aican_tool_call.ports import ToolCallAdapter

    from aican.configuration.settings import ToolLaunchSettings
    from aican.features.control.domain.calls import Action
    from aican.features.control.domain.ports import Outcome

TOOL_LAUNCH: Final = "tool_launch"


def launch_adapters(settings: ToolLaunchSettings) -> dict[str, ports.ToolLaunchAdapter]:
    return {name: adapter_named(tool_launch_adapter, name, "tool launch") for name in settings.adapters}


def runnable_with(calls: Iterable[ToolCallAdapter], settings: ToolLaunchSettings) -> Callable[[Action], bool]:
    runners = (*calls, *launch_adapters(settings).values())

    def runnable(action: Action) -> bool:
        return any(runner.runs(action) for runner in runners)

    return runnable


@dataclass(frozen=True, slots=True, kw_only=True)
class Launching:
    adapter: ports.ToolLaunchAdapter
    launcher: ports.ToolLaunch
    environment: Mapping[str, str]

    def runs(self, action: Action, /) -> bool:
        return self.adapter.runs(action)

    def targets(self, action: Action, arguments: Mapping[str, object], /) -> tuple[str, ...] | Refused:
        match self.adapter.targets(action, arguments):
            case targets.Refused(reason=reason):
                return Refused(reason=reason)
            case taken:
                return taken

    async def launch(self, action: Action, targets: tuple[str, ...], /) -> Outcome:
        launch = ports.Launch(action=action, targets=targets, environment=self.environment)
        outcome = await self.launcher.launch(launch)
        match outcome:
            case ports.Failed(reason=reason):
                return Failed(reason=reason)
            case ports.Started():
                return Done(value=None)
            case _:
                assert_never(outcome)


@asynccontextmanager
async def opened_launchers(
    settings: ToolLaunchSettings, environment: Mapping[str, str], publish: Publish
) -> AsyncGenerator[tuple[Launching, ...]]:
    async with AsyncExitStack() as stack:

        async def launching(name: str, adapter: ports.ToolLaunchAdapter) -> Launching:
            opening = adapter.opened(
                table_of(settings, name), context_of(TOOL_LAUNCH, publish, partial(table_of, settings, name))
            )
            launcher = await stack.enter_async_context(published(TOOL_LAUNCH, opening, publish))
            return Launching(adapter=adapter, launcher=launcher, environment=environment)

        yield tuple([await launching(name, adapter) for name, adapter in launch_adapters(settings).items()])
