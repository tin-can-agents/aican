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
    opened_tool_calls,
    opened_tool_watch,
    standards_of,
    switched_to,
    tool_calls_of,
    vocabulary_of,
    watched_tools,
)
from aican.entrypoints.control.tool_launch import runnable_with
from aican.entrypoints.control.tools import accepted_commands, declared_tools
from aican.entrypoints.lifecycle import Switched, draining_of, switched
from aican.features.control.abilities.recognize_orders.domain.repertoire import Command, Repertoire, ToolCommands
from aican.features.control.abilities.take_orders.domain.orders import Terms
from aican.features.control.abilities.take_orders.implementation.take_orders import TakenOrders

if TYPE_CHECKING:
    from collections.abc import Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_grammar.ports import Recognizer
    from aican_kernel.bus import Bus
    from aican_tool_call.ports import ToolCalls

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import AdaptedSection, Settings
    from aican.entrypoints.running import Running
    from aican.features.control.abilities.take_orders.domain.ports import Bridge
    from aican.features.control.abilities.watch_tools.implementation.tool_watch import ToolWatch


logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Local:
    repertoire: Repertoire
    control: Switched[None]
    watch: Switched[ToolWatch | None]
    grammar: Switched[Recognizer]
    calls: Switched[ToolCalls]
    orders: TakenOrders


def _repertoire(settings: Settings) -> Repertoire:
    adapter = tool_calls_of(settings.tool_calls)
    runnable = runnable_with(adapter, settings.tool_launch)
    tools = tuple(
        ToolCommands(
            alias=tool.alias,
            commands=tuple(
                Command(
                    name=each.name,
                    title=each.title,
                    action=each.action,
                    parameters=each.input_schema,
                    orderable=adapter.runs(each.action) and not adapter.answers(each.action),
                )
                for each in accepted_commands(settings.command_sheets, tool, runnable)
            ),
            auto=declared.auto,
            undo=declared.undo,
        )
        for declared, tool in zip(settings.tools, declared_tools(settings), strict=True)
    )
    return Repertoire(tools=tools, standards=standards_of(adapter))


def retuned_repertoire(repertoire: Repertoire, settings: Settings) -> Repertoire:
    declared = {tool.alias: tool for tool in settings.tools}
    tools = tuple(
        replace(tool, auto=declared[tool.alias].auto, undo=declared[tool.alias].undo) for tool in repertoire.tools
    )
    return replace(repertoire, tools=tools)


def _tool_calls_opened(settings: Settings, bus: Bus) -> AbstractAsyncContextManager[ToolCalls]:
    return opened_tool_calls(settings.tool_calls, bus.publish)


async def entered_local(
    adapters: AsyncExitStack,
    bridge: Bridge,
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

    local = Local(
        repertoire=_repertoire(running.settings),
        control=await adapters.enter_async_context(
            switched(nullcontext(None), draining_of(running.settings, "local_control"))
        ),
        watch=await adapters.enter_async_context(switched(_unwatched(), draining_of(running.settings, "tool_watch"))),
        grammar=await adapters.enter_async_context(switched(no_grammar(), draining_of(running.settings, "grammar"))),
        calls=await adapters.enter_async_context(
            switched(_tool_calls_opened(running.settings, bus), draining_of(running.settings, "tool_calls"))
        ),
        orders=TakenOrders(bridge=bridge, terms=terms),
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
    if _chosen(running.tool_calls) != _chosen(taken.tool_calls) and not await switched_to(
        local.calls, partial(_tool_calls_opened, taken, bus), "the tool calls are kept"
    ):
        taken = kept(taken, running, "tool_calls")
    return taken
