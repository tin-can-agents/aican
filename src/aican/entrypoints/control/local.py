import logging
from contextlib import AsyncExitStack, nullcontext
from dataclasses import dataclass, replace
from functools import partial
from typing import TYPE_CHECKING

from aican.configuration.reload import kept
from aican.entrypoints.adapters import section_of
from aican.entrypoints.control.orders import (
    no_grammar,
    opened_grammar,
    opened_local_control,
    opened_tool_watch,
    standards_of,
    switched_to,
    vocabulary_of,
    watched_tools,
)
from aican.entrypoints.control.tool_calls import opened_tool_calls, tool_calls_of
from aican.entrypoints.control.tool_launch import runnable_with
from aican.entrypoints.control.tools import accepted_commands, declared_tools
from aican.entrypoints.lifecycle import Switched, draining_of, switched
from aican.features.control.abilities.recognize_orders.domain.repertoire import (
    Command,
    Declared,
    Repertoire,
    ToolCommands,
)
from aican.features.control.abilities.take_orders.domain.orders import Refused, Terms
from aican.features.control.abilities.take_orders.implementation.take_orders import TakenOrders

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_grammar.ports import Recognizer
    from aican_kernel.bus import Bus
    from aican_local_control.choices import TransportChoice
    from aican_tool_call.ports import ToolCallAdapter

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import AdaptedSection, Settings, ToolSettings
    from aican.entrypoints.control.tool_calls import Carrying
    from aican.entrypoints.running import Running
    from aican.features.control.abilities.take_orders.domain.ports import Bridge
    from aican.features.control.abilities.watch_tools.implementation.tool_watch import ToolWatch
    from aican.features.control.domain.sheet import Command as SheetCommand


logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Ordering:
    bridge: Bridge
    choose: Callable[[str], Awaitable[TransportChoice]]


@dataclass(frozen=True, slots=True, kw_only=True)
class ServedOrders:
    taken: TakenOrders
    choose: Callable[[str], Awaitable[TransportChoice]]

    def cut(self) -> None:
        self.taken.cut()

    def pause(self) -> None:
        self.taken.pause()

    def resume(self) -> None:
        self.taken.resume()

    def notify(self, sentence: str, kind: str, /) -> Refused | None:
        return self.taken.notify(sentence, kind)

    async def choose_transport(self, name: str, /) -> TransportChoice:
        return await self.choose(name)


@dataclass(frozen=True, slots=True, kw_only=True)
class Local:
    repertoire: Repertoire
    control: Switched[None]
    watch: Switched[ToolWatch | None]
    grammar: Switched[Recognizer]
    calls: Switched[Carrying]
    orders: ServedOrders


def _orderable(command: SheetCommand, adapters: tuple[ToolCallAdapter, ...]) -> bool:
    runner = next((each for each in adapters if each.runs(command.action)), None)
    return runner is not None and not runner.answers(command.action) and command.hints.read_only is not True


def _declared_orders(tool: ToolSettings) -> dict[str, Declared]:
    return {name: Declared(command=order.command, scale=order.scale) for name, order in tool.orders.items()}


def _repertoire(settings: Settings) -> Repertoire:
    adapters = tuple(tool_calls_of(settings.tool_calls).values())
    runnable = runnable_with(adapters, settings.tool_launch)
    tools = tuple(
        ToolCommands(
            alias=tool.alias,
            commands=tuple(
                Command(
                    name=each.name,
                    title=each.title,
                    action=each.action,
                    parameters=each.input_schema,
                    orderable=_orderable(each, adapters),
                )
                for each in accepted_commands(settings.command_sheets, tool, runnable)
            ),
            auto=declared.auto,
            undo=declared.undo,
            orders=_declared_orders(declared),
        )
        for declared, tool in zip(settings.tools, declared_tools(settings), strict=True)
    )
    return Repertoire(tools=tools, standards=standards_of(adapters))


def retuned_repertoire(repertoire: Repertoire, settings: Settings) -> Repertoire:
    declared = {tool.alias: tool for tool in settings.tools}
    tools = tuple(
        replace(tool, auto=declared[tool.alias].auto, undo=declared[tool.alias].undo) for tool in repertoire.tools
    )
    return replace(repertoire, tools=tools)


def _tool_calls_opened(settings: Settings, repertoire: Repertoire, bus: Bus) -> AbstractAsyncContextManager[Carrying]:
    actions = tuple(command.action for tool in repertoire.tools for command in tool.commands)
    return opened_tool_calls(settings.tool_calls, actions, bus.publish)


async def entered_local(
    adapters: AsyncExitStack,
    ordering: Ordering,
    running: Running,
    language: LanguagePack,
    bus: Bus,
) -> Local:
    def terms() -> Mapping[str, Terms]:
        control = running.settings.local_control
        return {
            kind: Terms(
                expires_after=expires_after,
                uninterruptible_for=control.uninterruptible_for if kind in control.uninterruptible else 0.0,
            )
            for kind, expires_after in control.notifications.items()
        }

    repertoire = _repertoire(running.settings)
    local = Local(
        repertoire=repertoire,
        control=await adapters.enter_async_context(
            switched(nullcontext(None), draining_of(running.settings, "local_control"))
        ),
        watch=await adapters.enter_async_context(switched(_unwatched(), draining_of(running.settings, "tool_watch"))),
        grammar=await adapters.enter_async_context(switched(no_grammar(), draining_of(running.settings, "grammar"))),
        calls=await adapters.enter_async_context(
            switched(_tool_calls_opened(running.settings, repertoire, bus), draining_of(running.settings, "tool_calls"))
        ),
        orders=ServedOrders(taken=TakenOrders(bridge=ordering.bridge, terms=terms), choose=ordering.choose),
    )
    _ = await _open_grammar(local, running.settings, language, bus)
    return local


def _unwatched() -> AbstractAsyncContextManager[ToolWatch | None]:
    return nullcontext(None)


async def _open_local_control(local: Local, settings: Settings, bus: Bus) -> bool:
    opening = partial(opened_local_control, settings.local_control, local.orders, bus.publish)
    return await switched_to(local.control, opening, "local control is off")


async def _open_tool_watch(local: Local, settings: Settings, bus: Bus) -> bool:
    try:
        tools = watched_tools(settings.tool_watch, local.repertoire.tools)
    except LookupError as error:
        logger.warning("watched tools: off: %s", error)
        return False
    if not tools:
        return True
    opening = partial(opened_tool_watch, settings.tool_watch, tools, bus.publish)
    return await switched_to(local.watch, opening, "watched tools: off")


async def open_listeners(local: Local, settings: Settings, bus: Bus) -> None:
    _ = await _open_local_control(local, settings, bus)
    _ = await _open_tool_watch(local, settings, bus)


async def _open_grammar(local: Local, settings: Settings, language: LanguagePack, bus: Bus) -> bool:
    vocabulary = vocabulary_of(language.code, language.orders, language.channels, local.repertoire)
    if vocabulary is None:
        return True
    opening = partial(opened_grammar, settings.grammar, vocabulary, bus.publish)
    return await switched_to(local.grammar, opening, "orders are heard by their titles only, the grammar is off")


def _chosen(section: AdaptedSection) -> tuple[str, object]:
    return section.adapter, section_of(section)


async def rebuilt_local(
    local: Local, language: LanguagePack, running: Settings, settings: Settings, bus: Bus
) -> Settings:
    taken = settings
    if _chosen(running.local_control) != _chosen(taken.local_control) and not await _open_local_control(
        local, taken, bus
    ):
        taken = kept(taken, running, "local_control")
    if _chosen(running.tool_watch) != _chosen(taken.tool_watch) and not await _open_tool_watch(local, taken, bus):
        taken = kept(taken, running, "tool_watch")
    if _chosen(running.grammar) != _chosen(taken.grammar) and not await _open_grammar(local, taken, language, bus):
        taken = kept(taken, running, "grammar")
    if running.tool_calls != taken.tool_calls and not await switched_to(
        local.calls, partial(_tool_calls_opened, taken, local.repertoire, bus), "the tool calls are kept"
    ):
        taken = kept(taken, running, "tool_calls")
    return taken
