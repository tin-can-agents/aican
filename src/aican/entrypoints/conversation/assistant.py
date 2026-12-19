import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, assert_never

import anyio
from aican_assistant import ports
from aican_assistant.discovery import assistant_adapter
from aican_kernel.discovery import version_of

from aican.entrypoints.adapters import adapter_of, context_of, running_table, section_of
from aican.entrypoints.control.tools import declared_tools, ledger, own_tool_servers, relays
from aican.features.control.abilities.authorize_tools.domain.authorization import reachable
from aican.features.conversation.abilities.hold_conversation.domain.assistant import (
    AgentMessageChunk,
    ClipStopRequested,
    ToolCall,
    ToolCallCompleted,
    ToolCallUpdate,
    TurnEnded,
    TurnStarted,
    Unsaid,
)
from aican.features.conversation.domain.turn_taking import Recording
from aican.features.standby.domain.standby import AgentQuit, EndConfirmed, HungUp

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Publish

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import AssistantSettings, Settings
    from aican.entrypoints.control.relay import Relay
    from aican.entrypoints.control.tools import Serving
    from aican.features.control.domain.tool import Tool
    from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt, SessionUpdate
    from aican.features.conversation.abilities.hold_conversation.domain.ports import Assistant
    from aican.features.standby.domain.standby import Event as StandbyEvent

ASSISTANT: Final = "assistant"

logger = logging.getLogger(__name__)


def opened_assistant(
    current: Callable[[], AssistantSettings], publish: Publish
) -> AbstractAsyncContextManager[ports.AssistantPeer]:
    settings = current()
    adapter = adapter_of(assistant_adapter, settings, ASSISTANT)
    return adapter.opened(
        section_of(settings), context_of(ASSISTANT, publish, running_table(current, settings.adapter))
    )


async def unanswered_after_of(settings: AssistantSettings, publish: Publish) -> float:
    async with opened_assistant(lambda: settings, publish) as peer:
        return peer.unanswered_after


@dataclass(frozen=True, slots=True, kw_only=True)
class Asking:
    board: Callable[[], str]
    voice_ready: Callable[[], Awaitable[bool]]
    until_voice_ready: Callable[[], Awaitable[None]]
    check_clip: Callable[[str], Awaitable[None]]
    listen: Callable[[ports.Listen], Awaitable[ports.Listened]]
    control_listening: Callable[[ports.ListeningOrder], Awaitable[ports.Listened]]
    output: Callable[[ports.AgentOutput], None]


def _reachable(settings: Settings) -> tuple[Tool, ...]:
    return reachable(declared_tools(settings), ledger(settings.command_sheets).load())


def accepted_relays(settings: Settings, serving: Serving) -> tuple[Relay, ...]:
    return relays(_reachable(settings), serving)


def accepted_tools(settings: Settings, serving: Serving) -> ports.AcceptedTools:
    accepted = _reachable(settings)
    served = own_tool_servers(accepted, serving)
    return ports.AcceptedTools(
        servers=tuple(
            ports.ToolServer(name=alias, command=command, args=args) for alias, (command, args) in served.items()
        ),
        commands=tuple(tool.command for tool in accepted if tool.command is not None),
        secrets=tuple(dict.fromkeys(variable for tool in declared_tools(settings) for variable in tool.variables)),
    )


def bridge_of(
    language: LanguagePack,
    location: str,
    asking: Asking,
    heard: Callable[[SessionUpdate], Awaitable[None]],
    accepted: ports.AcceptedTools,
) -> ports.Bridge:
    async def told(update: ports.Update) -> None:
        await heard(update_of(update))

    words = ports.Words(
        instructions=language.instructions,
        reply=language.reply_tool_description,
        reply_text=language.reply_text_description,
        end_session=language.end_tool_description,
        end_session_text=language.end_text_description,
        board=language.board_tool_description,
        play=language.play_tool_description,
        play_path=language.play_path_description.format(directories=location),
        play_label=language.play_label_description,
        stop_clip=language.stop_clip_tool_description,
        listen=language.listen_tool_description,
        listen_name=language.listen_name_description,
        control_listening=language.control_listening_tool_description,
        refused_tool=language.refused_tool,
        new_session=language.new_session,
        failed_prompt=language.failed_prompt,
        compacting=language.compacting,
        still_compacting=language.still_compacting,
        compacted=language.compacted,
        unsaid=language.unsaid_reminder,
        unreported=language.unreported_reminder,
        foreground=language.foreground_refusal,
        unannounced=language.unannounced_refusal,
        command_action=language.command_action,
        search_action=language.search_action,
        web_action=language.web_action,
    )
    return ports.Bridge(
        words=words,
        version=version_of("aican"),
        heard=told,
        output=asking.output,
        board=asking.board,
        voice_ready=asking.voice_ready,
        until_voice_ready=asking.until_voice_ready,
        check_clip=asking.check_clip,
        listen=asking.listen,
        control_listening=asking.control_listening,
        accepted=accepted,
    )


def _activity_of(update: ports.Activity) -> SessionUpdate:
    match update:
        case ports.TurnStarted():
            return TurnStarted()
        case ports.TurnEnded(working=working):
            return TurnEnded(working=working)
        case ports.ToolCall(tool_call_id=tool_call_id, title=title):
            return ToolCall(tool_call_id=tool_call_id, title=title)
        case ports.ToolCallUpdate(tool_call_id=tool_call_id, title=title, at=at):
            return ToolCallUpdate(tool_call_id=tool_call_id, title=title, at=at)
        case ports.ToolCallCompleted(tool_call_id=tool_call_id, content=content):
            return ToolCallCompleted(tool_call_id=tool_call_id, content=content)
        case _:
            assert_never(update)


def update_of(update: ports.Update) -> SessionUpdate:
    match update:
        case ports.ClipStopRequested():
            return ClipStopRequested()
        case ports.Unsaid(said=said, written=written, ratio=ratio, floor=floor, text=text):
            return Unsaid(said=said, written=written, ratio=ratio, floor=floor, text=text)
        case ports.AgentMessageChunk(text=text, recording=recording, closing=closing):
            clip = None if recording is None else Recording(name=recording.name, path=recording.path)
            return AgentMessageChunk(text=text, recording=clip, closing=closing)
        case _:
            return _activity_of(update)


@dataclass(frozen=True, slots=True, kw_only=True)
class Spoken:
    assistant: ports.Assistant

    async def prompt(self, prompt: Prompt) -> None:
        await self.assistant.prompt(ports.Prompt(text=prompt.text, notes=prompt.notes))

    async def tell(self, text: str) -> None:
        await self.assistant.tell(text)

    async def cancel(self) -> None:
        await self.assistant.cancel()

    async def close(self) -> None:
        await self.assistant.close()

    async def end(self) -> None:
        await self.assistant.close()


class Line:
    def __init__(self, told: Callable[[StandbyEvent], None]) -> None:
        self._told: Callable[[StandbyEvent], None] = told
        self.hung_up: bool = False
        self._assistant: Assistant | None = None
        self._refusal: ports.ToolRefusal | None = None
        self._called: anyio.Event = anyio.Event()

    def take(self, assistant: Assistant, refusal: ports.ToolRefusal) -> None:
        self._assistant, self._refusal = assistant, refusal

    def free(self) -> None:
        self._assistant, self._refusal = None, None

    def call(self) -> None:
        self._called.set()

    async def prompt(self, prompt: Prompt) -> None:
        if self._assistant is None:
            logger.info("no agent to hear %r", prompt.text)
            return
        await self._assistant.prompt(prompt)

    async def tell(self, text: str) -> None:
        if self._assistant is not None:
            await self._assistant.tell(text)

    async def cancel(self) -> None:
        if self._assistant is not None:
            await self._assistant.cancel()

    def lost(self) -> None:
        _ = self._hang_up(HungUp())

    async def close(self) -> None:
        assistant = self._hang_up(HungUp())
        if assistant is not None:
            await assistant.close()

    async def end(self) -> None:
        assistant = self._hang_up(EndConfirmed())
        if assistant is not None:
            await assistant.end()

    def _hang_up(self, told: StandbyEvent) -> Assistant | None:
        assistant = self._assistant
        self.hung_up, self._called = True, anyio.Event()
        self._told(told)
        self.free()
        return assistant

    def hoist(self) -> None:
        if self._refusal is not None:
            self._refusal.hoist()

    def lower(self) -> bool:
        return self._refusal is not None and self._refusal.lower()

    async def held(self, conversation: Callable[[], Awaitable[None]]) -> None:
        while await self._hung_up_after(conversation):
            self._told(AgentQuit())
            logger.info("the agent is gone, the bridge waits for a new call")
            await self._called.wait()
            logger.info("a new call: the bridge launches a new agent")

    async def _hung_up_after(self, conversation: Callable[[], Awaitable[None]]) -> bool:
        self.hung_up = False
        await conversation()
        return self.hung_up
