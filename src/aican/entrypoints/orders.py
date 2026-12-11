import logging
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, assert_never

import anyio
from aican_grammar.discovery import grammar_adapter
from aican_grammar.vocabulary import Named, Vocabulary
from aican_local_control.discovery import local_control_adapter
from aican_tool_call import ports
from aican_tool_call.discovery import tool_call_adapter
from aican_tool_call.settings import TIMEOUT
from aican_tool_watch.discovery import tool_watch_adapter

from aican.entrypoints.adapters import adapter_of, context_of, section_of
from aican.entrypoints.lifecycle import Cut, published
from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Intent,
    level_intents,
    names_of,
    standard_domains,
)
from aican.features.control.abilities.watch_tools.domain.watch import watched_of
from aican.features.control.abilities.watch_tools.implementation.tool_watch import ToolWatch
from aican.features.control.domain.ports import Done, Failed
from aican.features.conversation.domain.turn_taking import CutAsked, NotificationAsked

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_grammar.ports import GrammarAdapter, Recognizer
    from aican_kernel.adapter import Publish, Section
    from aican_local_control.ports import LocalControlAdapter, Orders
    from aican_tool_watch.ports import ToolWatchAdapter
    from anyio.streams.memory import MemoryObjectSendStream

    from aican.configuration.settings import AdaptedSection, ToolCallsSettings
    from aican.entrypoints.lifecycle import Switched
    from aican.features.control.abilities.recognize_orders.domain.direct_orders import ToolCommands
    from aican.features.control.abilities.take_orders.domain.orders import Notification
    from aican.features.control.domain.action import DbusProperty
    from aican.features.control.domain.calls import MethodCall, PropertyRead, PropertyWrite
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
    tools: tuple[ToolCommands, ...],
) -> Vocabulary | None:
    names = tuple(Named(alias=each.alias, domains=each.domains) for each in names_of(tools))
    worded = any(sentences.get(intent) for intent in level_intents())
    if not worded and not any(each.domains for each in names):
        return None
    return Vocabulary(
        language=language, sentences=sentences, domains=standard_domains(), names=names, channels=channels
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


def opened_tool_calls(
    settings: ToolCallsSettings, timeout: float, publish: Publish
) -> AbstractAsyncContextManager[ports.ToolCalls]:
    adapter = adapter_of(tool_call_adapter, settings, "tool calls")
    section = {**section_of(settings), TIMEOUT: timeout}
    return published(TOOL_CALLS, adapter.opened(section, context_of(TOOL_CALLS, publish)), publish)


def _property(action: DbusProperty) -> ports.Property:
    return ports.Property(
        destination=action.destination,
        path=action.path,
        interface=action.interface,
        name=action.property,
        signature=action.signature,
    )


def _outcome(outcome: ports.Outcome | Cut) -> Outcome:
    match outcome:
        case Cut(port=port):
            return Failed(reason=f"cut: the {port} was replaced by a reload")
        case ports.Done(value=value):
            return Done(value=value)
        case ports.Failed(reason=reason):
            return Failed(reason=reason)
        case _:
            assert_never(outcome)


@dataclass(frozen=True, slots=True)
class Calling:
    calls: Switched[ports.ToolCalls]

    async def _through(self, carried: Callable[[ports.ToolCalls], Awaitable[ports.Outcome]]) -> Outcome:
        return _outcome(await self.calls.call(carried))

    async def call(self, call: MethodCall, /) -> Outcome:
        action = call.action
        method = ports.Method(
            destination=action.destination,
            path=action.path,
            interface=action.interface,
            member=action.member,
            signature=action.signature,
            returns=action.returns,
        )
        return await self._through(lambda calls: calls.call(method, call.values))

    async def read(self, read: PropertyRead, /) -> Outcome:
        return await self._through(lambda calls: calls.read(_property(read.action)))

    async def write(self, write: PropertyWrite, /) -> Outcome:
        return await self._through(lambda calls: calls.write(_property(write.action), write.value))
