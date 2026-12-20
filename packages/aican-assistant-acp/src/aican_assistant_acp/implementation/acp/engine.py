import logging
import os
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Final, TypedDict, assert_never, cast

import anyio
from acp import PROTOCOL_VERSION, Client, RequestError, spawn_agent_process
from acp.connection import StreamDirection
from acp.schema import (
    AcpMcpServer,
    AgentMessageChunk,
    AllowedOutcome,
    AudioContentBlock,
    ClientCapabilities,
    ClientSessionCapabilities,
    CompactionCapabilities,
    Cost,
    DeniedOutcome,
    EmbeddedResourceContentBlock,
    HttpHeader,
    HttpMcpServer,
    ImageContentBlock,
    Implementation,
    McpError,
    McpErrorResponse,
    McpResultResponse,
    McpServerStdio,
    PermissionOption,
    RequestPermissionResponse,
    ResourceContentBlock,
    SessionUpdateCompactionUpdate,
    SessionUpdateSubagentUpdate,
    SseMcpServer,
    SubagentCapabilities,
    TextContentBlock,
    ToolCallProgress,
    ToolCallStart,
    ToolCallUpdate,
    UsageUpdate,
)
from aican_assistant.ports import AgentMessageChunk as Spoken
from aican_assistant.ports import AgentOutput
from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem

from aican_assistant_acp.domain.action import OTHER, Hidden, shown_action
from aican_assistant_acp.domain.environment import environment_of, without
from aican_assistant_acp.domain.output import session_of, updates_of
from aican_assistant_acp.domain.permission import (
    Accepted,
    Option,
    Request,
    Selected,
    answer,
    foreground_notice,
    refusal,
    refused_name,
    speaks,
)
from aican_assistant_acp.domain.relaunch import GiveUp, Relaunch, after_a_death
from aican_assistant_acp.domain.reopening import Fresh, Load, Reopening, Resume, reopening
from aican_assistant_acp.domain.servers import (
    OWN_AFTER_A_STOP,
    OWN_SERVER,
    OWN_SPEAKING,
    Named,
    Shared,
    Unnamed,
    named,
    title_prefix,
)
from aican_assistant_acp.domain.session import (
    QUIET,
    Answered,
    Asked,
    Billed,
    Blocked,
    Called,
    ChildActed,
    ChildChanged,
    ChildSaid,
    Closed,
    Compacted,
    Compacting,
    Delegate,
    Deliver,
    Hold,
    Noticed,
    Prompted,
    Refuse,
    Rejected,
    Remind,
    Said,
    Spoke,
    Told,
    Unheard,
    UsedTool,
    step,
)
from aican_assistant_acp.domain.transport import Transport, Unreachable, transport
from aican_assistant_acp.implementation.acp.loopback import AUTHORIZATION, served_over_http
from aican_assistant_acp.implementation.acp.voice import Failure, Voice, relayed, voice_server

if TYPE_CHECKING:
    from asyncio import StreamReader
    from asyncio.subprocess import Process
    from collections.abc import AsyncGenerator, Awaitable, Callable
    from contextlib import AbstractAsyncContextManager

    from acp.client.connection import ClientSideConnection
    from acp.connection import StreamEvent
    from acp.schema import InitializeResponse
    from aican_assistant import ports
    from aican_kernel.adapter import Context
    from anyio.abc import TaskGroup

    from aican_assistant_acp.domain.agent import Agent, Launch, SessionStore, UnsaidLimits
    from aican_assistant_acp.domain.session import Heard, Outcome, Session
    from aican_assistant_acp.implementation.acp.stop import Stop
    from aican_assistant_acp.implementation.acp.voice import Relay, VoiceServer

CLIENT_NAME: Final = "aican"
OWN_SERVER_ID: Final = "aican-voice"
UNKNOWN_SERVER: Final = -32602
MILLISECONDS: Final = 1000
TERMINAL_OUTPUT: Final = {"terminal_output": True}
ORIGIN: Final = "_claude/origin"
BACKGROUND_WORK: Final = "task-notification"
ERROR_OUTPUT_DRAINED_WITHIN: Final = 1.0
IN_PROGRESS: Final = "in_progress"

REMINDED: Final = {
    Unheard.TEXT: "the agent wrote text it did not say: it is reminded to say it",
    Unheard.RESULT: "the agent said nothing of a background work that ended: it is reminded to say its result",
}

type Block = (
    TextContentBlock | ImageContentBlock | AudioContentBlock | ResourceContentBlock | EmbeddedResourceContentBlock
)

logger = logging.getLogger(__name__)


def _log_announcement(before: Session, after: Session) -> None:
    if after.unannounced and not before.unannounced:
        logger.info("the user's words start a turn: the agent's tools are refused until it speaks")
    elif before.unannounced and not after.unannounced and after.running:
        logger.info("the agent spoke: its tools are allowed again")


def _log_refusal(outcome: Refuse) -> None:
    if outcome.told:
        logger.info("the agent used a tool before speaking: its turn is cancelled and it is told to speak first")
    else:
        logger.info("the agent used a tool before speaking again: its turn is cancelled")


def compaction_log(status: str, error: str | None, seconds: float) -> str:
    match status:
        case "completed":
            return f"the agent compacted its context in {seconds:.1f} s"
        case "failed":
            return f"the agent failed to compact its context after {seconds:.1f} s: {error}"
        case _:
            return f"the agent's compaction of its context ended {status} after {seconds:.1f} s"


def now() -> datetime:
    return datetime.now().astimezone()


def _text(content: object) -> str:
    match content:
        case TextContentBlock(text=text):
            return text
        case _:
            return ""


def _table(value: object) -> dict[str, object]:
    return cast("dict[str, object]", value) if isinstance(value, dict) else {}


def _string(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _shown(update: ToolCallStart | ToolCallProgress, hidden: Hidden) -> str | None:
    match update:
        case ToolCallStart(title=title, kind=kind):
            return shown_action(title, kind or OTHER, hidden)
        case ToolCallProgress(title=str() as title, kind=kind):
            return shown_action(title, kind, hidden)
        case _:
            return None


def _called(update: ToolCallStart | ToolCallProgress, hidden: Hidden) -> Called:
    meta = _table(update.field_meta)
    given = _table(cast("object", update.raw_input))
    return Called(
        tool_call_id=update.tool_call_id,
        title=_shown(update, hidden),
        tool=_string(_table(meta.get("claudeCode")).get("toolName")),
        background=given.get("run_in_background") is True,
        status=update.status,
        exited="terminal_exit" in meta,
    )


def _reports(origin: object) -> bool:
    told = _table(origin)
    return told.get("kind") == BACKGROUND_WORK and "subkind" not in told


def _of_root(update: object, hidden: Hidden) -> Heard | None:
    match update:
        case AgentMessageChunk(content=content):
            return Said(text=_text(content))
        case ToolCallStart() | ToolCallProgress():
            return _called(update, hidden)
        case UsageUpdate(cost=Cost(), field_meta=meta):
            return Billed(reports=_reports(_table(meta).get(ORIGIN)))
        case _:
            return None


def _of_child(child: str, update: object, at: datetime, hidden: Hidden) -> Heard | None:
    match update:
        case AgentMessageChunk(content=content):
            return ChildSaid(session_id=child, text=_text(content))
        case ToolCallStart() | ToolCallProgress():
            shown = _shown(update, hidden)
            return None if shown is None else ChildActed(session_id=child, title=shown, at=at)
        case _:
            return None


def heard_of(update: object, at: datetime, child: str | None, hidden: Hidden) -> Heard | None:
    match update:
        case SessionUpdateSubagentUpdate(session_id=session_id, title=title, description=description, state=state):
            return ChildChanged(
                session_id=session_id, label=title or description, state=None if state is None else state.state
            )
        case _ if child is None:
            return _of_root(update, hidden)
        case _:
            return _of_child(child, update, at, hidden)


def _seconds(milliseconds: object) -> float | None:
    number = isinstance(milliseconds, int | float) and not isinstance(milliseconds, bool)
    return cast("float", milliseconds) / MILLISECONDS if number else None


def request_of(tool_call: ToolCallUpdate, options: list[PermissionOption], *, main: bool) -> Request:
    given = _table(cast("object", tool_call.raw_input))
    command = given.get("command")
    return Request(
        title=tool_call.title or "",
        kind=tool_call.kind,
        command=command if isinstance(command, str) else None,
        options=tuple(Option(option_id=option.option_id, kind=option.kind) for option in options),
        main=main,
        background=given.get("run_in_background") is True,
        timeout=_seconds(given.get("timeout")),
    )


def mcp_response(relayed: dict[str, object] | Failure) -> McpResultResponse | McpErrorResponse:
    match relayed:
        case Failure(code=code, message=message, data=data):
            return McpErrorResponse(error=McpError(code=code, message=message, data=data))
        case _:
            return McpResultResponse(result=relayed)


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
    directory: str
    accepted: Accepted
    stop: Stop
    lock: anyio.Lock
    unsaid: UnsaidLimits
    session: Session = QUIET
    root: str | None = None
    replaying: bool = False
    relay: Relay | None = None
    reminders: list[Callable[[Unheard], None]] = field(default_factory=list)
    delegations: list[Callable[[], None]] = field(default_factory=list)
    refusals: list[Callable[[Refuse], None]] = field(default_factory=list)
    deliveries: list[Callable[[tuple[str, ...]], None]] = field(default_factory=list)
    compacting_since: float | None = None

    def unannounced(self) -> bool:
        return self.session.unannounced

    async def _stepped(self, event: Heard) -> tuple[Outcome, ...]:
        async with self.lock:
            before = self.session
            self.session, outcomes = step(self.session, event)
            _log_announcement(before, self.session)
            for outcome in outcomes:
                await self._carried_out(outcome)
            return outcomes

    async def _carried_out(self, outcome: Outcome) -> None:
        if isinstance(outcome, Remind):
            logger.info(REMINDED[outcome.unheard])
            for remind in self.reminders:
                remind(outcome.unheard)
        elif isinstance(outcome, Delegate):
            logger.info("the agent is told to run its commands in the background or hand them out")
            for delegate in self.delegations:
                delegate()
        elif isinstance(outcome, Refuse):
            _log_refusal(outcome)
            for refuse in self.refusals:
                refuse(outcome)
        elif isinstance(outcome, Hold):
            logger.info("the user's words wait for the end of the agent's compaction")
            await self.bridge.heard(Spoken(text=self.bridge.words.still_compacting, recording=None, closing=False))
        elif isinstance(outcome, Deliver):
            logger.info("the agent's compaction is over: the words that waited for it are prompted")
            for deliver in self.deliveries:
                deliver(outcome.words)
        else:
            await self.bridge.heard(outcome)

    async def heard(self, event: Heard) -> None:
        _ = await self._stepped(event)

    async def held(self, event: Asked) -> bool:
        return Hold() in await self._stepped(event)

    async def _compaction(self, update: SessionUpdateCompactionUpdate) -> None:
        if update.status == IN_PROGRESS:
            if self.compacting_since is None:
                self.compacting_since = anyio.current_time()
                logger.info("the agent compacts its context")
            await self.heard(Compacting(text=self.bridge.words.compacting))
        elif self.compacting_since is not None:
            seconds = anyio.current_time() - self.compacting_since
            self.compacting_since = None
            logger.info(compaction_log(update.status, update.error, seconds))
            await self.heard(Compacted(text=self.bridge.words.compacted, stopped=self.stop.stopped))

    def observed(self, event: StreamEvent) -> None:
        if self.replaying:
            return
        for params in updates_of(event.message, sent=event.direction is StreamDirection.OUTGOING):
            conversation = self.root or session_of(params)
            self.bridge.output(AgentOutput(conversation=conversation, directory=self.directory, params=params))

    async def spoke(self, chunk: ports.AgentMessageChunk) -> None:
        await self.heard(Spoke(chunk=chunk))

    async def mcp_message(
        self, server_id: str, request_id: str, method: str, params: dict[str, object] | None = None, **_kwargs: object
    ) -> McpResultResponse | McpErrorResponse:
        del request_id
        if server_id != OWN_SERVER_ID or self.relay is None:
            message = f"no MCP server {server_id} on this client"
            return McpErrorResponse(error=McpError(code=UNKNOWN_SERVER, message=message))
        return mcp_response(await self.relay(method, params))

    async def auth_status_update(self, state: str, **_kwargs: object) -> None:
        logger.debug("the agent says its sign-in is: %s", state)

    async def session_update(self, session_id: str, update: object, **_kwargs: object) -> None:
        if self.replaying:
            return
        child = None if self.root in {None, session_id} else session_id
        if child is None and isinstance(update, SessionUpdateCompactionUpdate):
            await self._compaction(update)
            return
        words = self.bridge.words
        hidden = Hidden(command=words.command_action, search=words.search_action, web=words.web_action)
        if child is None and isinstance(update, ToolCallStart):
            await self.heard(UsedTool(speaking=speaks(update.title, update.kind, self.accepted)))
        event = heard_of(update, now(), child, hidden)
        if isinstance(event, Billed):
            logger.debug("the agent's work was billed, reporting a background work: %s", event.reports)
            await self.heard(Billed(reports=event.reports and not self.stop.stopped))
        elif event is not None:
            await self.heard(event)

    async def request_permission(
        self, session_id: str, tool_call: ToolCallUpdate, options: list[PermissionOption], **_kwargs: object
    ) -> RequestPermissionResponse:
        request = request_of(tool_call, options, main=session_id == self.root)
        if request.main:
            await self.heard(UsedTool(speaking=speaks(request.title, request.kind, self.accepted)))
        unannounced = request.main and self.session.unannounced
        decided = answer(request, self.accepted, stopped=self.stop.stopped, unannounced=unannounced)
        if unannounced:
            logger.info("a tool the agent asked for before speaking was refused: %s", refused_name(request))
        if decided.blocking:
            logger.info("a command the agent would run in the foreground was refused")
            await self.heard(Blocked())
        if decided.refused is not None:
            logger.info("tool refused to the agent: %s", decided.refused)
            await self.heard(Told(text=refusal(self.bridge.words.refused_tool, decided.refused)))
        match decided.outcome:
            case Selected(option_id=option_id):
                return RequestPermissionResponse(outcome=AllowedOutcome(option_id=option_id, outcome="selected"))
            case _:
                return RequestPermissionResponse(outcome=DeniedOutcome(outcome="cancelled"))


async def _requested(request: Awaitable[object], what: str) -> bool:
    try:
        _ = await request
    except (RequestError, ConnectionError) as error:
        logger.warning("the agent did not answer %s: %s", what, error)
        return False
    return True


@dataclass(slots=True, kw_only=True)
class _Agent:
    connection: ClientSideConnection
    session_id: str
    client: _Client
    saved: SessionStore
    tasks: TaskGroup
    watch: anyio.CancelScope

    async def _answered(self, texts: tuple[str, ...]) -> None:
        prompt: list[Block] = [TextContentBlock(text=text, type="text") for text in texts]
        answered = await _requested(self.connection.prompt(session_id=self.session_id, prompt=prompt), "a prompt")
        rejected = Rejected(text=self.client.bridge.words.failed_prompt)
        await self.client.heard(
            Answered(stopped=self.client.stop.stopped, limit=self.client.unsaid.current()) if answered else rejected
        )

    async def _turn(self, texts: tuple[str, ...]) -> None:
        await self.client.heard(Prompted())
        await self._answered(texts)

    def remind(self, unheard: Unheard) -> None:
        words = self.client.bridge.words
        reminder = words.unsaid if unheard is Unheard.TEXT else words.unreported
        _ = self.tasks.start_soon(self._answered, (reminder,))

    def delegate(self) -> None:
        notice = foreground_notice(self.client.bridge.words.foreground, self.client.accepted.foreground_limit)
        _ = self.tasks.start_soon(self._turn, (notice,))

    def refuse(self, refused: Refuse) -> None:
        _ = self.tasks.start_soon(self._refused, refused)

    async def _refused(self, refused: Refuse) -> None:
        await self.connection.cancel(session_id=self.session_id)
        if refused.told:
            await self._answered((self.client.bridge.words.unannounced, *refused.words))

    async def _asked(self, texts: tuple[str, ...]) -> None:
        if not await self.client.held(Asked(words=texts)):
            await self._answered(texts)

    def deliver(self, words: tuple[str, ...]) -> None:
        _ = self.tasks.start_soon(self._answered, words)

    async def prompt(self, prompt: ports.Prompt, /) -> None:
        _ = self.tasks.start_soon(self._asked, (*prompt.notes, prompt.text))

    async def tell(self, text: str, /) -> None:
        _ = self.tasks.start_soon(self._turn, (text,))

    async def close(self) -> None:
        self.watch.cancel()
        self.saved.forget()
        _ = await _requested(self.connection.close_session(session_id=self.session_id), "the close of its session")
        await self.client.heard(Closed())
        logger.info("ending the agent")
        self.tasks.cancel_scope.cancel()

    def interrupt(self) -> None:
        _ = self.tasks.start_soon(self.connection.cancel, self.session_id)

    async def cancel(self) -> None:
        logger.info("cancelling the agent's turn")
        await self.connection.cancel(session_id=self.session_id)


type Declared = HttpMcpServer | SseMcpServer | AcpMcpServer | McpServerStdio


def _servers(own: Declared, found: tuple[Named, ...]) -> list[Declared]:
    return [
        own,
        *(
            McpServerStdio(name=each.name, command=each.server.command, args=list(each.server.args), env=[])
            for each in found
        ),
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
        client_capabilities=ClientCapabilities(
            terminal=False,
            subagents=SubagentCapabilities(),
            session=ClientSessionCapabilities(compaction=CompactionCapabilities()),
            field_meta=TERMINAL_OUTPUT,
        ),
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


class _SessionMeta(TypedDict, total=False):
    pass


def _meta_of(agent: Agent) -> _SessionMeta:
    return cast("_SessionMeta", cast("object", agent.session_meta))


@dataclass(frozen=True, slots=True, kw_only=True)
class _Opening:
    connection: ClientSideConnection
    agent: Agent
    servers: list[Declared]
    client: _Client


@dataclass(frozen=True, slots=True, kw_only=True)
class _Starting:
    connection: ClientSideConnection
    agent: Agent
    found: tuple[Named, ...]
    client: _Client
    server: VoiceServer
    lasting: AsyncExitStack


async def _loaded(opening: _Opening, session_id: str) -> None:
    opening.client.replaying = True
    try:
        _ = await opening.connection.load_session(
            cwd=opening.agent.directory,
            session_id=session_id,
            mcp_servers=opening.servers,
            **_meta_of(opening.agent),
        )
    finally:
        opening.client.replaying = False


async def _reopened(opening: _Opening, plan: Reopening) -> str | None:
    try:
        match plan:
            case Resume(session_id=session_id):
                _ = await opening.connection.resume_session(
                    session_id=session_id,
                    cwd=opening.agent.directory,
                    mcp_servers=opening.servers,
                    **_meta_of(opening.agent),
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
    lost_the_previous: bool


def _transport(initialized: InitializeResponse) -> Transport | Unreachable:
    capabilities = initialized.agent_capabilities
    mcp = None if capabilities is None else capabilities.mcp_capabilities
    return transport(over_acp=mcp is not None and bool(mcp.acp), over_http=mcp is not None and bool(mcp.http))


def _reached(initialized: InitializeResponse, agent: Agent) -> Transport | Problem:
    if initialized.protocol_version != PROTOCOL_VERSION:
        message = f"the agent speaks ACP {initialized.protocol_version}, not {PROTOCOL_VERSION}"
        return Problem(category=Category.COULD_NOT_START, message=message, detail=agent.command)
    chosen = _transport(initialized)
    if isinstance(chosen, Unreachable):
        message = (
            "the agent takes no MCP server over ACP or over HTTP, so it cannot reach the bridge's own tools: "
            "it must advertise mcpCapabilities.acp or mcpCapabilities.http"
        )
        return Problem(category=Category.COULD_NOT_START, message=message, detail=agent.command)
    return chosen


async def _own_server(starting: _Starting, chosen: Transport) -> Declared:
    match chosen:
        case Transport.ACP:
            starting.client.relay = await starting.lasting.enter_async_context(relayed(starting.server))
            logger.info("the bridge's own tools are served to the agent over ACP")
            return AcpMcpServer(name=OWN_SERVER, server_id=OWN_SERVER_ID, type="acp")
        case Transport.HTTP:
            endpoint = await starting.lasting.enter_async_context(served_over_http(starting.server))
            authorization = HttpHeader(name=AUTHORIZATION, value=endpoint.authorization)
            return HttpMcpServer(name=OWN_SERVER, url=endpoint.url, headers=[authorization], type="http")
        case _:
            assert_never(chosen)


async def _session(starting: _Starting, bridge: ports.Bridge, saved: SessionStore) -> _Opened | Problem:
    initialized = await _initialized(starting.connection, bridge)
    reached = _reached(initialized, starting.agent)
    if isinstance(reached, Problem):
        return reached
    own = await _own_server(starting, reached)
    opening = _Opening(
        connection=starting.connection,
        agent=starting.agent,
        servers=_servers(own, starting.found),
        client=starting.client,
    )
    previous = saved.read()
    reopened = await _reopened(opening, _reopening(initialized, previous))
    if reopened is not None:
        logger.info("the agent reloaded its session %s", reopened)
        return _Opened(session_id=reopened, lost_the_previous=False)
    created = await opening.connection.new_session(
        cwd=opening.agent.directory, mcp_servers=opening.servers, **_meta_of(opening.agent)
    )
    saved.write(created.session_id)
    logger.info("the agent started a new session %s", created.session_id)
    return _Opened(session_id=created.session_id, lost_the_previous=previous is not None)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Died:
    detail: str


async def _survived(starting: _Starting, bridge: ports.Bridge, saved: SessionStore) -> _Opened | Problem | _Died:
    try:
        return await _session(starting, bridge, saved)
    except ConnectionError as error:
        return _Died(detail=str(error))


@dataclass(frozen=True, slots=True, kw_only=True)
class _Link:
    connection: ClientSideConnection
    process: Process
    opened: _Opened
    client: _Client
    saved: SessionStore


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
            saved=link.saved,
            tasks=tasks,
            watch=anyio.CancelScope(),
        )
        stop.listeners.append(agent.interrupt)
        link.client.reminders.append(agent.remind)
        link.client.delegations.append(agent.delegate)
        link.client.refusals.append(agent.refuse)
        link.client.deliveries.append(agent.deliver)
        _ = tasks.start_soon(_watched, link.process, agent, context)
        if link.opened.lost_the_previous:
            _ = tasks.start_soon(_noticed, link.client, bridge)
        await context.publish(Ready(brick=context.brick))
        await converse(agent)
        tasks.cancel_scope.cancel()


@asynccontextmanager
async def _quit_at_last[P](spawning: AbstractAsyncContextManager[P]) -> AsyncGenerator[P]:
    spawned = await spawning.__aenter__()
    try:
        yield spawned
    finally:
        with anyio.CancelScope(shield=True):
            _ = await spawning.__aexit__(None, None, None)


async def _line_of(errors: StreamReader) -> bytes | None:
    try:
        return await errors.readline()
    except ValueError:
        return None


async def logged_lines(errors: StreamReader) -> None:
    while (line := await _line_of(errors)) != b"":
        if line is None:
            logger.warning("the agent wrote a line on its error output too long to log")
        else:
            logger.info("the agent wrote on its error output: %s", line.decode(errors="replace").rstrip())


@asynccontextmanager
async def _error_output_logged(process: Process) -> AsyncGenerator[None]:
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(logged_lines, cast("StreamReader", process.stderr))
        try:
            yield
        finally:
            tasks.cancel_scope.deadline = anyio.current_time() + ERROR_OUTPUT_DRAINED_WITHIN


@dataclass(frozen=True, slots=True, kw_only=True)
class _Launching:
    launch: Launch
    stop: Stop
    context: Context
    bridge: ports.Bridge
    converse: ports.Converse
    found: tuple[Named, ...]
    accepted: Accepted


async def _attempted(launching: _Launching) -> _Died | None:
    agent = launching.launch.agent
    bridge = launching.bridge
    client = _Client(
        bridge=bridge,
        directory=agent.directory,
        accepted=launching.accepted,
        stop=launching.stop,
        lock=anyio.Lock(),
        unsaid=launching.launch.unsaid,
    )
    voice = Voice(bridge=bridge, spoke=client.spoke, meta=agent.tool_meta, unannounced=client.unannounced)
    async with (
        AsyncExitStack() as lasting,
        _quit_at_last(
            spawn_agent_process(
                cast("Client", cast("object", client)),
                agent.command,
                *agent.args,
                env=environment_of(without(agent.inherited, bridge.accepted.secrets), os.environ, agent.environment),
                cwd=agent.directory,
                use_unstable_protocol=True,
                observers=[client.observed],
            )
        ) as (connection, process),
    ):
        await lasting.enter_async_context(_error_output_logged(process))
        starting = _Starting(
            connection=connection,
            agent=agent,
            found=launching.found,
            client=client,
            server=voice_server(voice, OWN_SERVER),
            lasting=lasting,
        )
        session = await _survived(starting, bridge, launching.launch.saved)
        match session:
            case _Died():
                return session
            case Problem(category=category, message=message, detail=detail):
                await _failed(launching.context, category, message, detail)
                return None
            case _Opened():
                client.root = session.session_id
                link = _Link(
                    connection=connection, process=process, opened=session, client=client, saved=launching.launch.saved
                )
                await _conversing(link, launching.stop, bridge, launching.converse, launching.context)
                return None
            case _:
                assert_never(session)


async def _launched(launching: _Launching, deaths: int) -> None:
    died = await _attempted(launching)
    if died is None:
        return
    agent = launching.launch.agent
    decided = after_a_death(deaths + 1, relaunches=agent.relaunches, pause=agent.relaunch_after)
    match decided:
        case Relaunch(after=after):
            logger.warning("the agent died before its session was open, launched again in %s s: %s", after, died.detail)
            await anyio.sleep(after)
            await _launched(launching, deaths + 1)
        case GiveUp(deaths=times):
            message = f"the agent died {times} times before its session was open"
            await _failed(launching.context, Category.COULD_NOT_START, message, died.detail)
        case _:
            assert_never(decided)


async def served(launch: Launch, stop: Stop, context: Context, bridge: ports.Bridge, converse: ports.Converse) -> None:
    agent = launch.agent
    found = named(bridge.accepted.servers)
    if isinstance(found, Unnamed | Shared):
        await _failed(context, Category.COULD_NOT_START, "the accepted tools cannot be served", _clash(found))
        return
    accepted = Accepted(
        prefixes=tuple(title_prefix(agent.tool_title, each.name) for each in found),
        commands=frozenset(bridge.accepted.commands),
        own=title_prefix(agent.tool_title, OWN_SERVER),
        after_a_stop=OWN_AFTER_A_STOP,
        speaking=OWN_SPEAKING,
        foreground_limit=agent.foreground_limit,
    )
    launching = _Launching(
        launch=launch, stop=stop, context=context, bridge=bridge, converse=converse, found=found, accepted=accepted
    )
    try:
        await _launched(launching, 0)
    except OSError as error:
        await _failed(context, Category.COULD_NOT_START, "the agent could not be launched", str(error))
