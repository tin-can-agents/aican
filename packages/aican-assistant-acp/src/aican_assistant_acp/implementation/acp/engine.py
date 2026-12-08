import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Final, assert_never, cast

import anyio
from acp import PROTOCOL_VERSION, Client, RequestError, spawn_agent_process
from acp.schema import (
    AcpMcpServer,
    AgentMessageChunk,
    AllowedOutcome,
    AudioContentBlock,
    ClientCapabilities,
    DeniedOutcome,
    EmbeddedResourceContentBlock,
    HttpMcpServer,
    ImageContentBlock,
    Implementation,
    McpServerStdio,
    PermissionOption,
    RequestPermissionResponse,
    ResourceContentBlock,
    SessionUpdateSubagentUpdate,
    SseMcpServer,
    SubagentCapabilities,
    TextContentBlock,
    ToolCallProgress,
    ToolCallStart,
    ToolCallUpdate,
)
from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem

from aican_assistant_acp.domain.permission import Accepted, Option, Request, Selected, answer, refusal
from aican_assistant_acp.domain.reopening import Fresh, Load, Reopening, Resume, reopening
from aican_assistant_acp.domain.servers import Named, Shared, Unnamed, named, title_prefix
from aican_assistant_acp.domain.session import (
    QUIET,
    Acted,
    Answered,
    ChildActed,
    ChildChanged,
    ChildSaid,
    Noticed,
    Prompted,
    Said,
    Told,
    prompt_meta,
    step,
)
from aican_assistant_acp.implementation.file.saved_session import SavedSession

if TYPE_CHECKING:
    from asyncio.subprocess import Process
    from collections.abc import Awaitable

    from acp.client.connection import ClientSideConnection
    from acp.schema import InitializeResponse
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
        case _:
            return ""


def _of_root(update: object) -> Heard | None:
    match update:
        case AgentMessageChunk(content=content):
            return Said(text=_text(content))
        case ToolCallStart() | ToolCallProgress():
            return Acted()
        case _:
            return None


def _of_child(child: str, update: object, at: datetime) -> Heard | None:
    match update:
        case AgentMessageChunk(content=content):
            return ChildSaid(session_id=child, text=_text(content))
        case ToolCallStart(title=title) | ToolCallProgress(title=str() as title):
            return ChildActed(session_id=child, title=title, at=at)
        case _:
            return None


def heard_of(update: object, at: datetime, child: str | None) -> Heard | None:
    match update:
        case SessionUpdateSubagentUpdate(session_id=session_id, title=title, description=description, state=state):
            return ChildChanged(
                session_id=session_id, label=title or description, state=None if state is None else state.state
            )
        case _ if child is None:
            return _of_root(update)
        case _:
            return _of_child(child, update, at)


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
    root: str | None = None
    replaying: bool = False

    async def heard(self, event: Heard) -> None:
        async with self.lock:
            self.session, updates = step(self.session, event)
            for update in updates:
                await self.bridge.heard(update)

    async def session_update(self, session_id: str, update: object, **_kwargs: object) -> None:
        if self.replaying:
            return
        child = None if self.root in {None, session_id} else session_id
        event = heard_of(update, now(), child)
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


async def _initialized(connection: ClientSideConnection, bridge: ports.Bridge) -> InitializeResponse:
    return await connection.initialize(
        protocol_version=PROTOCOL_VERSION,
        client_capabilities=ClientCapabilities(terminal=False, subagents=SubagentCapabilities()),
        client_info=Implementation(name=CLIENT_NAME, version=bridge.version),
    )


def _reopening(initialized: InitializeResponse, saved: str | None) -> Reopening:
    capabilities = initialized.agent_capabilities
    sessions = None if capabilities is None else capabilities.session_capabilities
    return reopening(
        saved,
        resumes=sessions is not None and sessions.resume is not None,
        loads=capabilities is not None and bool(capabilities.load_session),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _Opening:
    connection: ClientSideConnection
    agent: Agent
    servers: list[HttpMcpServer | SseMcpServer | AcpMcpServer | McpServerStdio]
    client: _Client


async def _loaded(opening: _Opening, session_id: str) -> None:
    opening.client.replaying = True
    try:
        _ = await opening.connection.load_session(
            cwd=opening.agent.directory, session_id=session_id, mcp_servers=opening.servers
        )
    finally:
        opening.client.replaying = False


async def _reopened(opening: _Opening, plan: Reopening) -> str | None:
    try:
        match plan:
            case Resume(session_id=session_id):
                _ = await opening.connection.resume_session(
                    session_id=session_id, cwd=opening.agent.directory, mcp_servers=opening.servers
                )
                return session_id
            case Load(session_id=session_id):
                await _loaded(opening, session_id)
                return session_id
            case Fresh():
                return None
            case _:
                assert_never(plan)
    except RequestError as error:
        logger.warning("the agent could not reload its session: %s", error)
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class _Opened:
    session_id: str
    fresh: bool


async def _session(opening: _Opening, bridge: ports.Bridge, saved: SavedSession) -> _Opened | Problem:
    initialized = await _initialized(opening.connection, bridge)
    if initialized.protocol_version != PROTOCOL_VERSION:
        return Problem(
            category=Category.COULD_NOT_START,
            message=f"the agent speaks ACP {initialized.protocol_version}, not {PROTOCOL_VERSION}",
            detail=opening.agent.command,
        )
    reopened = await _reopened(opening, _reopening(initialized, saved.read()))
    if reopened is not None:
        logger.info("the agent reloaded its session %s", reopened)
        return _Opened(session_id=reopened, fresh=False)
    created = await opening.connection.new_session(cwd=opening.agent.directory, mcp_servers=opening.servers)
    saved.write(created.session_id)
    logger.info("the agent started a new session %s", created.session_id)
    return _Opened(session_id=created.session_id, fresh=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Link:
    connection: ClientSideConnection
    process: Process
    opened: _Opened
    client: _Client


async def _noticed(client: _Client, bridge: ports.Bridge) -> None:
    await bridge.until_voice_ready()
    await client.heard(Noticed(text=bridge.words.new_session))


async def _conversing(
    link: _Link, stop: Stop, bridge: ports.Bridge, converse: ports.Converse, context: Context
) -> None:
    async with anyio.create_task_group() as tasks:
        agent = _Agent(
            connection=link.connection,
            session_id=link.opened.session_id,
            client=link.client,
            tasks=tasks,
            watch=anyio.CancelScope(),
        )
        stop.listeners.append(agent.cancel)
        _ = tasks.start_soon(_watched, link.process, agent, context)
        if link.opened.fresh:
            _ = tasks.start_soon(_noticed, link.client, bridge)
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
            opening = _Opening(connection=connection, agent=agent, servers=_servers(found), client=client)
            session = await _session(opening, bridge, SavedSession(Path(agent.session_file)))
            if isinstance(session, Problem):
                await _failed(context, session.category, session.message, session.detail)
                return
            client.root = session.session_id
            link = _Link(connection=connection, process=process, opened=session, client=client)
            await _conversing(link, stop, bridge, converse, context)
    except OSError as error:
        await _failed(context, Category.COULD_NOT_START, "the agent could not be launched", str(error))
