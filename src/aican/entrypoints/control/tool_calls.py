from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, Protocol

from aican_tool_call.discovery import tool_call_adapter
from aican_tool_call.ports import Applications, Failed, ToolCalls

from aican.entrypoints.adapters import adapter_named, context_of, table_of
from aican.entrypoints.lifecycle import published

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Publish
    from aican_tool_call.ports import Action, Call, NoOpening, Outcome, Presence, ToolCallAdapter

    from aican.configuration.settings import ToolCallsSettings

    type Runs = Callable[[Action], bool]

TOOL_CALLS: Final = "tool_calls"
NO_APPLICATION: Final = Failed(reason="no adapter of the tool calls knows whether an application runs")


class Carrying(ToolCalls, Applications, Protocol): ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Carrier:
    runs: Runs
    calls: ToolCalls


@dataclass(frozen=True, slots=True)
class Carriers:
    carriers: tuple[Carrier, ...]

    async def call(self, call: Call, /) -> Outcome:
        for carrier in self.carriers:
            if carrier.runs(call.action):
                return await carrier.calls.call(call)
        return Failed(reason="no adapter of the tool calls runs this command")

    def _applications(self) -> Applications | None:
        return next((each.calls for each in self.carriers if isinstance(each.calls, Applications)), None)

    async def presence(self, actions: tuple[Action, ...], /) -> Presence | Failed:
        applications = self._applications()
        return NO_APPLICATION if applications is None else await applications.presence(actions)

    async def taken(self, name: str, /) -> Outcome:
        applications = self._applications()
        return NO_APPLICATION if applications is None else await applications.taken(name)

    async def open_targets(self, actions: tuple[Action, ...], targets: tuple[str, ...], /) -> Outcome | NoOpening:
        applications = self._applications()
        return NO_APPLICATION if applications is None else await applications.open_targets(actions, targets)


def tool_calls_of(settings: ToolCallsSettings) -> dict[str, ToolCallAdapter]:
    return {name: adapter_named(tool_call_adapter, name, "tool calls") for name in settings.adapters}


@asynccontextmanager
async def opened_tool_calls(
    settings: ToolCallsSettings, actions: tuple[Action, ...], publish: Publish
) -> AsyncGenerator[Carrying]:
    async with AsyncExitStack() as stack:

        async def carrier(name: str, adapter: ToolCallAdapter) -> Carrier:
            opening = adapter.opened(
                table_of(settings, name), context_of(TOOL_CALLS, publish, partial(table_of, settings, name))
            )
            return Carrier(
                runs=adapter.runs, calls=await stack.enter_async_context(published(TOOL_CALLS, opening, publish))
            )

        yield Carriers(
            tuple(
                [
                    await carrier(name, adapter)
                    for name, adapter in tool_calls_of(settings).items()
                    if any(adapter.runs(action) for action in actions)
                ]
            )
        )
