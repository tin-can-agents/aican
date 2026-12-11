import logging
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, assert_never

import anyio
from aican_grammar.discovery import grammar_adapter
from aican_grammar.vocabulary import Named, Vocabulary
from aican_local_control.discovery import local_control_adapter
from aican_tool_call import ports, standards
from aican_tool_call.discovery import tool_call_adapter
from aican_tool_watch.discovery import tool_watch_adapter

from aican.entrypoints.adapters import adapter_of, context_of, section_of
from aican.entrypoints.lifecycle import Cut, published
from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Intent,
    Repertoire,
    level_intents,
    names_of,
)
from aican.features.control.abilities.recognize_orders.domain.standards import (
    Aim,
    Level,
    Standard,
    StandardOrder,
    standard_domains,
)
from aican.features.control.abilities.serve_tools.domain.one_instance import Presence
from aican.features.control.abilities.serve_tools.domain.ports import NoOpening
from aican.features.control.abilities.watch_tools.domain.watch import watched_of
from aican.features.control.abilities.watch_tools.implementation.tool_watch import ToolWatch
from aican.features.control.domain.calls import launches
from aican.features.control.domain.ports import Done, Failed
from aican.features.conversation.domain.turn_taking import CutAsked, NotificationAsked

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_grammar.ports import GrammarAdapter, Recognizer
    from aican_kernel.adapter import Publish, Section
    from aican_local_control.ports import LocalControlAdapter, Orders
    from aican_tool_watch.ports import ToolWatchAdapter
    from anyio.streams.memory import MemoryObjectSendStream

    from aican.configuration.settings import AdaptedSection, ToolCallsSettings
    from aican.entrypoints.lifecycle import Switched
    from aican.features.control.abilities.recognize_orders.domain.direct_orders import ToolCommands
    from aican.features.control.abilities.recognize_orders.domain.standards import Standards
    from aican.features.control.abilities.take_orders.domain.orders import Notification
    from aican.features.control.domain.calls import Action, Call
    from aican.features.control.domain.ports import Outcome
    from aican.features.control.domain.running import Running
    from aican.features.conversation.domain.turn_taking import Event

LOCAL_CONTROL: Final = "local_control"
TOOL_WATCH: Final = "tool_watch"
GRAMMAR: Final = "grammar"
logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class AskedOfTheConversation:
    events: MemoryObjectSendStream[Event]

    def cut(self) -> None:
        self.events.send_nowait(CutAsked(at=anyio.current_time()))

    def notify(self, notification: Notification, /) -> None:
        self.events.send_nowait(
            NotificationAsked(
                sentence=notification.sentence,
                kind=notification.kind,
                expires_after=notification.terms.expires_after,
                uninterruptible_for=notification.terms.uninterruptible_for,
            )
        )


@asynccontextmanager
async def controlled(
    adapter: LocalControlAdapter, section: Section, orders: Orders, publish: Publish
) -> AsyncGenerator[None]:
    opening = adapter.opened(section, context_of(LOCAL_CONTROL, publish))
    async with published(LOCAL_CONTROL, opening, publish) as control, anyio.create_task_group() as tasks:
        await tasks.start(control.serve, orders)
        yield
        tasks.cancel_scope.cancel()


def watched_tools(tools: tuple[ToolCommands, ...]) -> ToolWatch | None:
    watched = tuple(
        found
        for tool in tools
        if (found := watched_of(tool.alias, tuple(each.action for each in tool.commands))) is not None
    )
    return ToolWatch(tools=watched) if watched else None


@asynccontextmanager
async def watched(
    adapter: ToolWatchAdapter, section: Section, watch: ToolWatch, publish: Publish
) -> AsyncGenerator[ToolWatch]:
    opening = adapter.opened(section, context_of(TOOL_WATCH, publish))
    async with published(TOOL_WATCH, opening, publish) as watcher, anyio.create_task_group() as tasks:
        await tasks.start(watcher.serve, watch)
        yield watch
        tasks.cancel_scope.cancel()


def vocabulary_of(
    language: str,
    sentences: Mapping[str, tuple[str, ...]],
    channels: Mapping[str, tuple[str, ...]],
    repertoire: Repertoire,
) -> Vocabulary | None:
    names = tuple(Named(alias=each.alias, domains=each.domains) for each in names_of(repertoire))
    worded = any(sentences.get(intent) for intent in level_intents())
    if not worded and not any(each.domains for each in names):
        return None
    return Vocabulary(
        language=language,
        sentences=sentences,
        domains=standard_domains(repertoire.standards),
        names=names,
        channels=channels,
    )


@asynccontextmanager
async def _built(
    adapter: GrammarAdapter, section: Section, vocabulary: Vocabulary, publish: Publish
) -> AsyncGenerator[Recognizer]:
    async with adapter.opened(section, context_of(GRAMMAR, publish)) as grammar:
        yield await anyio.to_thread.run_sync(grammar.built, vocabulary)


def recognizing(
    adapter: GrammarAdapter, section: Section, vocabulary: Vocabulary, publish: Publish
) -> AbstractAsyncContextManager[Recognizer]:
    return published(GRAMMAR, _built(adapter, section, vocabulary, publish), publish)


def _unrecognized(_text: str, /) -> None:
    return None


def no_grammar() -> AbstractAsyncContextManager[Recognizer]:
    return nullcontext(_unrecognized)


@dataclass(frozen=True, slots=True, kw_only=True)
class Recognizing:
    switch: Switched[Recognizer]

    def __call__(self, text: str, /) -> Intent | None:
        heard = self.switch.current(text)
        return (
            None
            if heard is None
            else Intent(name=heard.name, tool=heard.tool, channel=heard.channel, slots=heard.slots)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Players:
    switch: Switched[ToolWatch | None]

    def __call__(self) -> tuple[Running, ...]:
        watch = self.switch.current
        return () if watch is None else watch.running()


async def switched_to[P](switch: Switched[P], opening: AbstractAsyncContextManager[P], off: str) -> bool:
    try:
        await switch.switch(opening)
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("%s: %s", off, error)
        return False
    return True


def opened_local_control(
    settings: AdaptedSection, orders: Orders, publish: Publish
) -> AbstractAsyncContextManager[None]:
    return controlled(
        adapter_of(local_control_adapter, settings, "local control"), section_of(settings), orders, publish
    )


def opened_tool_watch(
    settings: AdaptedSection, watch: ToolWatch, publish: Publish
) -> AbstractAsyncContextManager[ToolWatch]:
    return watched(adapter_of(tool_watch_adapter, settings, "tool watch"), section_of(settings), watch, publish)


def opened_grammar(
    settings: AdaptedSection, vocabulary: Vocabulary, publish: Publish
) -> AbstractAsyncContextManager[Recognizer]:
    return recognizing(adapter_of(grammar_adapter, settings, "grammar"), section_of(settings), vocabulary, publish)


TOOL_CALLS: Final = "tool_calls"


def tool_calls_of(settings: ToolCallsSettings) -> ports.ToolCallAdapter:
    return adapter_of(tool_call_adapter, settings, "tool calls")


def opened_tool_calls(settings: ToolCallsSettings, publish: Publish) -> AbstractAsyncContextManager[ports.ToolCalls]:
    opening = tool_calls_of(settings).opened(section_of(settings), context_of(TOOL_CALLS, publish))
    return published(TOOL_CALLS, opening, publish)


def runnable_with(adapter: ports.ToolCallAdapter) -> Callable[[Action], bool]:
    def runnable(action: Action) -> bool:
        return launches(action) or adapter.runs(action)

    return runnable


def _order(order: standards.StandardOrder) -> StandardOrder:
    level = order.level
    return StandardOrder(
        intent=order.intent,
        command=order.command,
        undoable=order.undoable,
        direct=order.direct,
        level=None if level is None else Level(slot=level.slot, scale=level.scale, parameter=level.parameter),
        aim=Aim(order.aim.value),
    )


def standards_of(adapter: ports.ToolCallAdapter) -> Standards:
    return tuple(
        Standard(prefix=each.prefix, domain=each.domain, orders=tuple(map(_order, each.orders)))
        for each in adapter.standards
    )


def _cut(cut: Cut) -> Failed:
    return Failed(reason=f"cut: the {cut.port} was replaced by a reload")


def _outcome(outcome: ports.Outcome) -> Outcome:
    match outcome:
        case ports.Done(value=value):
            return Done(value=value)
        case ports.Failed(reason=reason):
            return Failed(reason=reason)
        case _:
            assert_never(outcome)


@dataclass(frozen=True, slots=True)
class Calling:
    calls: Switched[ports.ToolCalls]

    async def call(self, call: Call, /) -> Outcome:
        carried = ports.Call(
            action=call.action, parameters=call.parameters, arguments=call.arguments, instance=call.instance
        )
        outcome = await self.calls.call(lambda calls: calls.call(carried))
        return _cut(outcome) if isinstance(outcome, Cut) else _outcome(outcome)

    async def presence(self, actions: tuple[Action, ...], /) -> Presence | Failed:
        presence = await self.calls.call(lambda calls: calls.presence(actions))
        match presence:
            case Cut():
                return _cut(presence)
            case ports.Failed(reason=reason):
                return Failed(reason=reason)
            case ports.Presence(name=name, running=running, strays=strays):
                return Presence(name=name, running=running, strays=strays)
            case _:
                assert_never(presence)

    async def taken(self, name: str, /) -> Outcome:
        outcome = await self.calls.call(lambda calls: calls.taken(name))
        return _cut(outcome) if isinstance(outcome, Cut) else _outcome(outcome)

    async def open_targets(self, actions: tuple[Action, ...], targets: tuple[str, ...], /) -> Outcome | NoOpening:
        outcome = await self.calls.call(lambda calls: calls.open_targets(actions, targets))
        match outcome:
            case Cut():
                return _cut(outcome)
            case ports.NoOpening():
                return NoOpening()
            case _:
                return _outcome(outcome)
