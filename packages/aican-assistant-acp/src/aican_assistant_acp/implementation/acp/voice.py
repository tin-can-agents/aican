import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import PurePath
from typing import TYPE_CHECKING, Final, Protocol, cast

import anyio
from aican_assistant.ports import AgentMessageChunk, ClipStopRequested, Listen, ListeningOrder, Recording
from mcp import types
from mcp.server.lowlevel.server import Server
from mcp.server.runner import modern_on_request
from mcp.shared.direct_dispatcher import create_direct_dispatcher_pair
from mcp.shared.exceptions import MCPError
from pydantic import BaseModel, ValidationError

from aican_assistant_acp.domain.servers import OWN_SPEAKING

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping

    from aican_assistant import ports
    from aican_assistant.ports import Listened
    from mcp.server.context import ServerRequestContext

REPLY: Final = "reply"
END_SESSION: Final = "end_session"
BOARD: Final = "board"
PLAY: Final = "play"
STOP_CLIP: Final = "stop_clip"
LISTEN: Final = "listen"
CONTROL_LISTENING: Final = "control_listening"
METHOD_NOT_FOUND: Final = -32601
VOICE_UNAVAILABLE: Final = (
    "not said: the voice is down, the speech server does not answer, so the user heard nothing of this reply. "
    "Do not send it again yet: you are told as soon as the voice is back."
)

type VoiceServer = Server[object]

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Failure:
    code: int
    message: str
    data: object


class Relay(Protocol):
    async def __call__(self, method: str, params: Mapping[str, object] | None, /) -> dict[str, object] | Failure: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Voice:
    bridge: ports.Bridge
    spoke: Callable[[AgentMessageChunk], Awaitable[None]]
    meta: Mapping[str, object]
    unannounced: Callable[[], bool]


class _Text(BaseModel):
    text: str


class _Clip(BaseModel):
    path: str
    label: str = ""


class _Listen(BaseModel):
    name: str = ""
    shuffled: bool | None = None
    repeat: bool | None = None


class _Order(BaseModel):
    order: ListeningOrder


def _done(text: str) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)])


def _error(text: str) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=True)


def _texted(text: str) -> dict[str, object]:
    return {"type": "object", "properties": {"text": {"type": "string", "description": text}}, "required": ["text"]}


def _tool(name: str, description: str, schema: Mapping[str, object], meta: Mapping[str, object]) -> types.Tool:
    return types.Tool.model_validate(
        {"name": name, "description": description, "inputSchema": dict(schema), "_meta": dict(meta)}
    )


def tools_of(words: ports.Words, meta: Mapping[str, object]) -> list[types.Tool]:
    empty: dict[str, object] = {"type": "object", "properties": {}}
    clip: dict[str, object] = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": words.play_path},
            "label": {"type": "string", "description": words.play_label},
        },
        "required": ["path"],
    }
    listen: dict[str, object] = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": words.listen_name},
            "shuffled": {"type": "boolean"},
            "repeat": {"type": "boolean"},
        },
    }
    order: dict[str, object] = {
        "type": "object",
        "properties": {"order": {"type": "string", "enum": [each.value for each in ListeningOrder]}},
        "required": ["order"],
    }
    return [
        _tool(REPLY, words.reply, _texted(words.reply_text), meta),
        _tool(END_SESSION, words.end_session, _texted(words.end_session_text), meta),
        _tool(BOARD, words.board, empty, meta),
        _tool(PLAY, words.play, clip, meta),
        _tool(STOP_CLIP, words.stop_clip, empty, meta),
        _tool(LISTEN, words.listen, listen, meta),
        _tool(CONTROL_LISTENING, words.control_listening, order, meta),
    ]


async def _replied(voice: Voice, arguments: Mapping[str, object]) -> types.CallToolResult:
    try:
        text = _Text.model_validate(dict(arguments)).text
    except ValidationError as error:
        return _error(str(error))
    if not await voice.bridge.voice_ready():
        logger.warning("reply not said, the speech server does not answer: %r", text)
        return _error(VOICE_UNAVAILABLE)
    logger.info("reply received from the agent: %r", text)
    await voice.spoke(AgentMessageChunk(text=text, recording=None, closing=False))
    return _done("sent")


async def _ended(voice: Voice, arguments: Mapping[str, object]) -> types.CallToolResult:
    try:
        text = _Text.model_validate(dict(arguments)).text
    except ValidationError as error:
        return _error(str(error))
    logger.info("goodbye received from the agent: %r, the session ends after it", text)
    await voice.spoke(AgentMessageChunk(text=text, recording=None, closing=True))
    return _done("ending")


async def _played(voice: Voice, arguments: Mapping[str, object]) -> types.CallToolResult:
    try:
        asked = _Clip.model_validate(dict(arguments))
        await voice.bridge.check_clip(asked.path)
    except (ValidationError, ValueError) as error:
        logger.info("play refused: %s", error)
        return _error(str(error))
    name = PurePath(asked.path).name
    logger.info("clip received from the agent: %s, after %r", name, asked.label)
    await voice.spoke(
        AgentMessageChunk(text=asked.label, recording=Recording(name=name, path=asked.path), closing=False)
    )
    return _done("sent")


async def _clip_stopped(voice: Voice, _arguments: Mapping[str, object]) -> types.CallToolResult:
    logger.info("clip stop asked by the agent")
    await voice.bridge.heard(ClipStopRequested())
    return _done("stopping the clip")


async def _listened(voice: Voice, arguments: Mapping[str, object]) -> types.CallToolResult:
    try:
        asked = _Listen.model_validate(dict(arguments))
    except ValidationError as error:
        return _error(str(error))
    logger.info("listening asked by the agent: %r", asked.name)
    return _outcome(await voice.bridge.listen(Listen(name=asked.name, shuffled=asked.shuffled, repeat=asked.repeat)))


async def _listening_controlled(voice: Voice, arguments: Mapping[str, object]) -> types.CallToolResult:
    try:
        asked = _Order.model_validate(dict(arguments))
    except ValidationError as error:
        return _error(str(error))
    logger.info("listening controlled by the agent: %s", asked.order.value)
    return _outcome(await voice.bridge.control_listening(asked.order))


def _outcome(listened: Listened) -> types.CallToolResult:
    return _error(listened.text) if listened.refused else _done(listened.text)


async def _board(voice: Voice, _arguments: Mapping[str, object]) -> types.CallToolResult:
    logger.info("board read by the agent")
    await anyio.lowlevel.checkpoint()
    return _done(voice.bridge.board())


type Tool = Callable[[Voice, Mapping[str, object]], Awaitable[types.CallToolResult]]

TOOLS: Final[Mapping[str, Tool]] = {
    REPLY: _replied,
    END_SESSION: _ended,
    BOARD: _board,
    PLAY: _played,
    STOP_CLIP: _clip_stopped,
    LISTEN: _listened,
    CONTROL_LISTENING: _listening_controlled,
}


async def called(voice: Voice, name: str, arguments: Mapping[str, object]) -> types.CallToolResult:
    if name not in TOOLS:
        return _error(f"unknown tool: {name}")
    if name not in OWN_SPEAKING and voice.unannounced():
        logger.info("a tool of the bridge the agent called before speaking was refused: %s", name)
        return _error(voice.bridge.words.unannounced)
    return await TOOLS[name](voice, arguments)


def voice_server(voice: Voice, name: str) -> VoiceServer:
    listed = tools_of(voice.bridge.words, voice.meta)

    async def list_tools(
        _context: ServerRequestContext[object], _params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=listed)

    async def call_tool(
        _context: ServerRequestContext[object], params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        return await called(voice, params.name, params.arguments or {})

    return Server(
        name,
        version=voice.bridge.version,
        instructions=voice.bridge.words.instructions,
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )


async def refused_request(_context: object, method: str, _params: Mapping[str, object] | None) -> dict[str, object]:
    raise MCPError(code=METHOD_NOT_FOUND, message="Method not found", data=method)


async def ignored_notification(_context: object, _method: str, _params: Mapping[str, object] | None) -> None:
    await anyio.lowlevel.checkpoint()


@asynccontextmanager
async def relayed(server: VoiceServer) -> AsyncGenerator[Relay]:
    async with server.lifespan(server) as state, anyio.create_task_group() as tasks:
        caller, served = create_direct_dispatcher_pair(raise_handler_exceptions=False)
        await tasks.start(served.run, modern_on_request(server, state), ignored_notification)
        await tasks.start(caller.run, refused_request, ignored_notification)

        async def relay(method: str, params: Mapping[str, object] | None, /) -> dict[str, object] | Failure:
            try:
                return await caller.send_raw_request(method, params)
            except MCPError as error:
                return Failure(
                    code=error.error.code, message=error.error.message, data=cast("object", error.error.data)
                )

        try:
            yield relay
        finally:
            caller.close()
            served.close()
