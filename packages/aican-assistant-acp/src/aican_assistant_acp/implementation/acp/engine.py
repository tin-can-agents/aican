import logging
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Final, assert_never, cast

import anyio
from acp import PROTOCOL_VERSION, Client, RequestError, spawn_agent_process
from acp.schema import (
    AcpMcpServer,
    AgentMessageChunk,
    AllowedOutcome,
    AudioContentBlock,
    ClientCapabilities,
    ContentToolCallContent,
    DeniedOutcome,
    EmbeddedResourceContentBlock,
    HttpMcpServer,
    ImageContentBlock,
    Implementation,
    McpServerStdio,
    PermissionOption,
    RequestPermissionResponse,
    ResourceContentBlock,
    SseMcpServer,
    TextContentBlock,
    ToolCallProgress,
    ToolCallStart,
    ToolCallUpdate,
)
from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem

from aican_assistant_acp.domain.permission import Accepted, Option, Request, Selected, answer, refusal
from aican_assistant_acp.domain.servers import Named, Shared, Unnamed, named, title_prefix
from aican_assistant_acp.domain.session import (
    QUIET,
    Answered,
    Prompted,
    Said,
    Told,
    ToolChanged,
    ToolStarted,
    prompt_meta,
    step,
)

if TYPE_CHECKING:
    from asyncio.subprocess import Process
    from collections.abc import Awaitable, Sequence

    from acp.client.connection import ClientSideConnection
    from aican_assistant import ports
    from aican_kernel.adapter import Context
    from anyio.abc import TaskGroup

    from aican_assistant_acp.domain.agent import Agent
    from aican_assistant_acp.domain.session import Heard, Session
    from aican_assistant_acp.implementation.acp.stop import Stop

CLIENT_NAME: Final = "aican"

type Block = (
    TextContentBlock | ImageContentBlock | AudioContentBlock | ResourceContentBlock | EmbeddedResourceContentBlock
)

logger = logging.getLogger(__name__)


def now() -> datetime:
    return datetime.now().astimezone()


def _text(content: object) -> str:
    match content:
        case TextContentBlock(text=text):
            return text
        case ContentToolCallContent(content=TextContentBlock(text=text)):
            return text
        case _:
            return ""


def _texts(contents: Sequence[object] | None) -> str:
    return "\n".join(text for text in map(_text, contents or []) if text)


def heard_of(update: object, at: datetime) -> Heard | None:
    match update:
        case AgentMessageChunk(content=content):
            return Said(text=_text(content))
        case ToolCallStart(tool_call_id=tool_call_id, title=title):
            return ToolStarted(tool_call_id=tool_call_id, title=title)
        case ToolCallProgress(tool_call_id=tool_call_id, title=title, status=status, content=content):
            return ToolChanged(tool_call_id=tool_call_id, title=title, status=status, content=_texts(content), at=at)
        case _:
            return None


def request_of(tool_call: ToolCallUpdate, options: list[PermissionOption]) -> Request:
    raw = cast("object", tool_call.raw_input)
    command = cast("dict[str, object]", raw).get("command") if isinstance(raw, dict) else None
    return Request(
        title=tool_call.title or "",
        kind=tool_call.kind,
        command=command if isinstance(command, str) else None,
        options=tuple(Option(option_id=option.option_id, kind=option.kind) for option in options),
    )


def _clash(clash: Unnamed | Shared) -> str:
    match clash:
        case Unnamed(alias=alias):
            return f"the tool {alias!r} gives no MCP server name: use letters or digits"
        case Shared(first=first, second=second, name=name):
            return f"the tools {first!r} and {second!r} would share the MCP server {name}"
        case _:
            assert_never(clash)


@dataclass(slots=True, kw_only=True)
class _Client:
    bridge: ports.Bridge
    accepted: Accepted
    stop: Stop
    lock: anyio.Lock
    session: Session = QUIET

    async def heard(self, event: Heard) -> None:
        async with self.lock:
            self.session, updates = step(self.session, event)
            for update in updates:
                await self.bridge.heard(update)

    async def session_update(self, session_id: str, update: object, **_kwargs: object) -> None:
        del session_id
        event = heard_of(update, now())
        if event is not None:
            await self.heard(event)

    async def request_permission(
        self, session_id: str, tool_call: ToolCallUpdate, options: list[PermissionOption], **_kwargs: object
    ) -> RequestPermissionResponse:
        del session_id
        decided = answer(request_of(tool_call, options), self.accepted, stopped=self.stop.stopped)
        if decided.refused is not None:
            logger.info("tool refused to the agent: %s", decided.refused)
            await self.heard(Told(text=refusal(self.bridge.words.refused_tool, decided.refused)))
        match decided.outcome:
            case Selected(option_id=option_id):
                return RequestPermissionResponse(outcome=AllowedOutcome(option_id=option_id, outcome="selected"))
            case _:
                return RequestPermissionResponse(outcome=DeniedOutcome(outcome="cancelled"))


async def _requested(request: Awaitable[object], what: str) -> None:
    try:
        _ = await request
    except (RequestError, ConnectionError) as error:
        logger.warning("the agent did not answer %s: %s", what, error)


@dataclass(slots=True, kw_only=True)
class _Agent:
    connection: ClientSideConnection
    session_id: str
    client: _Client
    tasks: TaskGroup
    watch: anyio.CancelScope

    async def _turn(self, text: str, meta: dict[str, str]) -> None:
        await self.client.heard(Prompted())
        prompt: list[Block] = [TextContentBlock(text=text, type="text")]
        await _requested(self.connection.prompt(session_id=self.session_id, prompt=prompt, **meta), "a prompt")
        await self.client.heard(Answered())

    async def prompt(self, prompt: ports.Prompt, /) -> None:
        _ = self.tasks.start_soon(self._turn, prompt.text, prompt_meta(prompt))

    async def tell(self, text: str, /) -> None:
        _ = self.tasks.start_soon(self._turn, text, dict[str, str]())

    async def close(self) -> None:
        self.watch.cancel()
        await _requested(self.connection.close_session(session_id=self.session_id), "the close of its session")
        logger.info("ending the agent")
        self.tasks.cancel_scope.cancel()

    def cancel(self) -> None:
        _ = self.tasks.start_soon(self.connection.cancel, self.session_id)


def _servers(found: tuple[Named, ...]) -> list[HttpMcpServer | SseMcpServer | AcpMcpServer | McpServerStdio]:
    return [
        McpServerStdio(name=each.name, command=each.server.command, args=list(each.server.args), env=[])
        for each in found
    ]


async def _failed(context: Context, category: Category, message: str, detail: str) -> None:
    logger.warning("%s: %s", message, detail)
    await context.publish(
        Failed(brick=context.brick, problem=Problem(category=category, message=message, detail=detail))
    )


async def _watched(process: Process, agent: _Agent, context: Context) -> None:
    with agent.watch:
        status = await process.wait()
        await _failed(context, Category.STOPPED_WHILE_RUNNING, "the agent stopped", f"exit status {status}")
        agent.tasks.cancel_scope.cancel()


async def _session(
    connection: ClientSideConnection, agent: Agent, bridge: ports.Bridge, found: tuple[Named, ...]
) -> str | Problem:
    initialized = await connection.initialize(
        protocol_version=PROTOCOL_VERSION,
        client_capabilities=ClientCapabilities(terminal=False),
        client_info=Implementation(name=CLIENT_NAME, version=bridge.version),
    )
    if initialized.protocol_version != PROTOCOL_VERSION:
        return Problem(
            category=Category.COULD_NOT_START,
            message=f"the agent speaks ACP {initialized.protocol_version}, not {PROTOCOL_VERSION}",
            detail=agent.command,
        )
    created = await connection.new_session(cwd=agent.directory, mcp_servers=_servers(found))
    return created.session_id


@dataclass(frozen=True, slots=True, kw_only=True)
class _Link:
    connection: ClientSideConnection
    process: Process
    session_id: str
    client: _Client


async def _conversing(link: _Link, stop: Stop, converse: ports.Converse, context: Context) -> None:
    async with anyio.create_task_group() as tasks:
        agent = _Agent(
            connection=link.connection,
            session_id=link.session_id,
            client=link.client,
            tasks=tasks,
            watch=anyio.CancelScope(),
        )
        stop.listeners.append(agent.cancel)
        _ = tasks.start_soon(_watched, link.process, agent, context)
        await context.publish(Ready(brick=context.brick))
        await converse(agent)
        tasks.cancel_scope.cancel()


async def served(agent: Agent, stop: Stop, context: Context, bridge: ports.Bridge, converse: ports.Converse) -> None:
    found = named(bridge.accepted.servers)
    if isinstance(found, Unnamed | Shared):
        await _failed(context, Category.COULD_NOT_START, "the accepted tools cannot be served", _clash(found))
        return
    accepted = Accepted(
        prefixes=tuple(title_prefix(agent.tool_title, each.name) for each in found),
        commands=frozenset(bridge.accepted.commands),
    )
    client = _Client(bridge=bridge, accepted=accepted, stop=stop, lock=anyio.Lock())
    try:
        async with spawn_agent_process(
            cast("Client", cast("object", client)),
            agent.command,
            *agent.args,
            env=agent.environment,
            cwd=agent.directory,
            transport_kwargs={"stderr": None},
        ) as (connection, process):
            session = await _session(connection, agent, bridge, found)
            if isinstance(session, Problem):
                await _failed(context, session.category, session.message, session.detail)
                return
            link = _Link(connection=connection, process=process, session_id=session, client=client)
            await _conversing(link, stop, converse, context)
    except OSError as error:
        await _failed(context, Category.COULD_NOT_START, "the agent could not be launched", str(error))
