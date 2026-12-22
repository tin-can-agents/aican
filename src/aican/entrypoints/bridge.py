import logging
import math
import os
import signal
import sysconfig
from argparse import ArgumentParser, Namespace
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Final, Never, Protocol, assert_never, cast

import anyio
from aican_kernel.bus import Bus
from pydantic import TypeAdapter

from aican.configuration.language import LanguagePack, language_pack
from aican.configuration.log_config import logging_of, reapply_logging
from aican.configuration.reload import Configuration, Loaded, keeps_adapter, kept_logging, logging_changed
from aican.configuration.sections import Refused, report, validated
from aican.configuration.settings import Settings, default_config_file, history_directory, read_config
from aican.entrypoints.adapters import context_of, section_of
from aican.entrypoints.commands.running_bridge import pid_file as bridge_pid_file
from aican.entrypoints.commands.service import launch_failure
from aican.entrypoints.commands.session import START, STOP
from aican.entrypoints.control.relay import relaying
from aican.entrypoints.control.tools import Serving
from aican.entrypoints.conversation.agent_output import opened_agent_output
from aican.entrypoints.conversation.assistant import (
    ASSISTANT,
    Asking,
    Line,
    Spoken,
    accepted_relays,
    accepted_tools,
    bridge_of,
    opened_assistant,
)
from aican.entrypoints.conversation.call import voice_followed
from aican.entrypoints.conversation.updates import AssistantSide
from aican.entrypoints.crashes import crash_file_of, watching_crashes, watching_hangs
from aican.entrypoints.error_reporting import reporting_errors
from aican.entrypoints.hangup import Effects, chooser, ending_on_termination, forwarded, reload_on
from aican.entrypoints.lifecycle import draining_of, published, switched, watching
from aican.entrypoints.logs import configure_logging, run_logged
from aican.entrypoints.speaking.audio_source import CLIP_SOURCE, location_of, opened_clips
from aican.entrypoints.speaking.listening import ListeningDesk
from aican.entrypoints.speaking.speech import SPEECH_SYNTHESIS
from aican.entrypoints.standby import Awake, Sentry, standing
from aican.entrypoints.transport import (
    TRANSPORT,
    Carrier,
    Exchange,
    Told,
    TransportSwitch,
    carried,
    opened_transport,
)
from aican.entrypoints.voice import Wiring, converse
from aican.features.conversation.abilities.hold_conversation.domain.assistant import SessionUpdate
from aican.features.conversation.abilities.hold_conversation.implementation.work_board import WorkBoard
from aican.features.conversation.domain.board import EMPTY_BOARD
from aican.features.speaking.abilities.play_clip.implementation.clip_file import check_clip
from aican.libraries.pid_file.pid_file import Taken, Written, written

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Awaitable, Callable
    from contextlib import AbstractAsyncContextManager

    from aican_assistant import ports
    from aican_kernel.launches import Environment
    from aican_local_control.choices import TransportChoice
    from aican_transport.ports import Transport
    from anyio.abc import TaskGroup, TaskStatus
    from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

    from aican.entrypoints.commands.service import Replace
    from aican.entrypoints.lifecycle import Switched, Watch
    from aican.entrypoints.voice import Conversing
    from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
    from aican.features.conversation.abilities.hold_conversation.domain.ports import Assistant
    from aican.features.speaking.abilities.play_clip.domain.ports import Clips

logger = logging.getLogger(__name__)

type Retune = Callable[[Settings], Awaitable[Settings]]

BUFFER = 16
ASLEEP_AMONG: Final = "AICAN_ASLEEP_AMONG"
AMONG: Final = TypeAdapter[frozenset[str]](frozenset[str])


def now() -> datetime:
    return datetime.now().astimezone()


def _clip_check(source: Clips) -> Callable[[str], Awaitable[None]]:
    async def check(path: str) -> None:
        await anyio.to_thread.run_sync(partial(check_clip, path, source=source))

    return check


@dataclass(frozen=True, slots=True, kw_only=True)
class Logged:
    assistant: Assistant

    async def prompt(self, prompt: Prompt) -> None:
        logger.info("forwarded %r%s", prompt.text, " after an interruption" if prompt.interrupted else "")
        await self.assistant.prompt(prompt)

    async def tell(self, text: str) -> None:
        logger.info("told the assistant %r", text)
        await self.assistant.tell(text)

    async def cancel(self) -> None:
        logger.info("cancelled the assistant's turn: its acknowledgement answered the words")
        await self.assistant.cancel()

    async def close(self) -> None:
        await self.assistant.close()

    async def end(self) -> None:
        await self.assistant.end()


def _log_pid_file(outcome: Written | Taken) -> None:
    match outcome:
        case Written(path=path):
            logger.info("process %d written to %s, where aican settings reload finds it", os.getpid(), path)
        case Taken(path=path):
            logger.warning("%s is held by another bridge: aican settings reload reaches that one, not this one", path)
        case _:
            assert_never(outcome)


@dataclass(frozen=True, slots=True, kw_only=True)
class Reloading:
    configuration: Configuration
    hangups: AsyncIterable[object]
    sessions: AsyncIterable[int]
    rewatch: Callable[[float], None]


@dataclass(slots=True, kw_only=True)
class _Serving:
    settings: Settings


def relogged(running: Settings, settings: Settings) -> Settings:
    if not logging_changed(running, settings):
        return settings
    refused = reapply_logging(
        logging_of(settings.log_file, settings.log_retention, settings.logging),
        running=logging_of(running.log_file, running.log_retention, running.logging),
    )
    if refused is not None:
        logger.warning("the logging is kept: %s", refused.reason)
        return kept_logging(settings, running=running)
    logger.info("logging reapplied")
    return settings


async def _retune_all(
    serving: _Serving,
    rewatch: Callable[[float], None],
    retune: Callable[[Settings], Awaitable[Settings]],
    settings: Settings,
) -> Settings:
    logged = relogged(serving.settings, settings)
    rewatch(logged.hang_after)
    serving.settings = await retune(logged)
    return serving.settings


class Converse(Protocol):
    async def __call__(
        self,
        settings: Settings,
        language: LanguagePack,
        side: AssistantSide,
        wiring: Wiring,
        /,
        *,
        task_status: TaskStatus[Conversing],
    ) -> None: ...


@dataclass(slots=True, kw_only=True)
class _Service:
    converse: Converse
    serving: _Serving
    language: LanguagePack
    configuration: Configuration
    sentry: Sentry
    bus: Bus
    updates_in: MemoryObjectSendStream[SessionUpdate]
    updates_out: MemoryObjectReceiveStream[SessionUpdate]
    voice_watch: Watch
    transport_watch: Watch
    line: Line
    board: WorkBoard
    output: Callable[[ports.AgentOutput], None]
    choose_transport: Callable[[str], Awaitable[TransportChoice]]
    loaded: anyio.Event = field(default_factory=anyio.Event)
    conversing: Conversing | None = None
    relaunch: anyio.CancelScope = field(default_factory=anyio.CancelScope)

    @property
    def awake(self) -> Awake:
        return Awake(call=self.line.call, leave=self.leave, grace=lambda: self.serving.settings.standby.after)

    async def leave(self) -> None:
        if self.conversing is None:
            self.sentry.asleep.set()
            return
        await self.conversing.leave()

    async def retune(self, settings: Settings) -> Settings:
        if not self.sentry.woken.is_set():
            if not keeps_adapter(self.serving.settings.transport, settings.transport):
                self._relaunched()
            return settings
        return await (await self._conversing()).retune(settings)

    def restarting(self, keys: tuple[str, ...]) -> None:
        if not self.sentry.woken.is_set() and any(key.partition(".")[0] == "transport" for key in keys):
            self._relaunched()

    def _relaunched(self) -> None:
        logger.info("the transport changed while the bridge sleeps: it starts again to launch it")
        self.sentry.asleep.set()
        self.relaunch.cancel()

    async def live(self, transports: Switched[Transport]) -> None:
        exchange = Exchange()
        told = Told(
            frames=exchange.heard,
            stalled=exchange.waited,
            arrived=self.sentry.arrived,
            departed=self.sentry.departed,
        )
        carrier = Carrier(settings=self.serving.settings.transport)
        switch = TransportSwitch(
            transports=transports,
            carrier=carrier,
            watch=self.transport_watch,
            changed=self.sentry.transport_changed,
        )
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(carried, transports, exchange.sent, told, carrier)
            await self.sentry.woken.wait()
            _ = tasks.start_soon(self._until_asleep, tasks.cancel_scope)
            await self._talk(switch, exchange, tasks)
            tasks.cancel_scope.cancel()

    async def _until_asleep(self, scope: anyio.CancelScope) -> None:
        await self.sentry.asleep.wait()
        scope.cancel()

    async def _talk(self, transports: TransportSwitch, exchange: Exchange, tasks: TaskGroup) -> None:
        publish = self.bus.publish
        context = context_of(CLIP_SOURCE, publish, partial(section_of, self.serving.settings.clips.source))
        opening = opened_clips(self.serving.settings.clips.source, context)
        async with published(CLIP_SOURCE, opening, publish) as clips:
            wiring = Wiring(
                transport=transports,
                exchange=exchange,
                spoke=self.sentry.spoke,
                called=self.sentry.called,
                bus=self.bus,
                clips=clips,
                listening=ListeningDesk(),
                choose_transport=self.choose_transport,
            )
            await self.line.held(partial(self._conversation, wiring, tasks))

    def _bridge(self, wiring: Wiring, greeted: anyio.Event) -> ports.Bridge:
        settings = self.serving.settings

        async def until_voice_ready() -> None:
            await greeted.wait()
            await self.voice_watch.until_ready()

        return bridge_of(
            self.language,
            location_of(settings.clips.source),
            Asking(
                board=self.board.report,
                voice_ready=self.voice_watch.is_ready,
                until_voice_ready=until_voice_ready,
                check_clip=_clip_check(wiring.clips),
                listen=wiring.listening.listen,
                control_listening=wiring.listening.control,
                output=self.output,
            ),
            self.updates_in.send,
            accepted_tools(settings, self._serving_tools()),
        )

    def _serving_tools(self) -> Serving:
        return Serving(
            scripts=Path(sysconfig.get_path("scripts")),
            config=self.configuration.path,
            sockets=bridge_pid_file().with_name("tools"),
        )

    async def _load(self, peer: ports.AssistantPeer, wiring: Wiring, tasks: TaskGroup) -> None:
        if self.conversing is not None:
            return
        side = AssistantSide(
            assistant=Logged(assistant=self.line),
            updates=self.updates_out,
            board=self.board,
            tool_refusal=self.line,
            unanswered_after=peer.unanswered_after,
            attributes=peer.attributes,
            worked=self.sentry.worked,
        )

        async def conversing(*, task_status: TaskStatus[Conversing]) -> None:
            await self.converse(self.serving.settings, self.language, side, wiring, task_status=task_status)

        self.conversing = cast("Conversing", await tasks.start(conversing))
        self.loaded.set()

    async def _conversing(self) -> Conversing:
        while self.conversing is None:
            await self.loaded.wait()
        return self.conversing

    async def _conversation(self, wiring: Wiring, tasks: TaskGroup) -> None:
        publish = self.bus.publish
        greeted, reached = anyio.Event(), anyio.Event()
        self.board.board = EMPTY_BOARD
        async with (
            published(ASSISTANT, opened_assistant(lambda: self.serving.settings.assistant, publish), publish) as peer,
            anyio.create_task_group() as loading,
        ):
            _ = loading.start_soon(self._load, peer, wiring, tasks)

            async def talk_to(assistant: ports.Assistant) -> None:
                reached.set()
                self.line.take(Spoken(assistant=assistant), peer.tool_refusal)
                try:
                    await (await self._conversing()).started()
                    greeted.set()
                    await voice_followed(self.voice_watch, self.line.tell, self.language.voice_back)
                finally:
                    self.line.free()

            async with relaying(accepted_relays(self.serving.settings, self._serving_tools())):
                await peer.serve(self._bridge(wiring, greeted), talk_to)
        conversing = await self._conversing()
        if not reached.is_set():
            await self._unreached(conversing)
        await conversing.ended()

    async def _unreached(self, conversing: Conversing) -> None:
        logger.warning("the agent could not start: the bridge stays and waits for a new call")
        await conversing.failed()
        self.line.lost()


async def serve(
    converse: Converse, settings: Settings, language: LanguagePack, reloading: Reloading, there: frozenset[str]
) -> Asleep | None:
    updates_in, updates_out = anyio.create_memory_object_stream[SessionUpdate](math.inf)
    requests_in, requests_out = anyio.create_memory_object_stream[object](math.inf)
    bus = Bus(buffer=BUFFER)

    def opening() -> AbstractAsyncContextManager[Switched[Transport]]:
        context = context_of(TRANSPORT, bus.publish, partial(section_of, settings.transport))
        transport = published(TRANSPORT, opened_transport(settings.transport, context), bus.publish)
        return switched(transport, draining_of(settings, TRANSPORT))

    with standing() as sentry:
        async with (
            updates_in,
            updates_out,
            requests_in,
            requests_out,
            opened_agent_output(settings.agent_output, history_directory(), now, bus.publish) as output,
            watching(bus, SPEECH_SYNTHESIS) as voice_watch,
            watching(bus, TRANSPORT) as transport_watch,
            anyio.create_task_group() as tasks,
        ):
            service = _Service(
                converse=converse,
                serving=_Serving(settings=settings),
                language=language,
                configuration=reloading.configuration,
                sentry=sentry,
                bus=bus,
                updates_in=updates_in,
                updates_out=updates_out,
                voice_watch=voice_watch,
                transport_watch=transport_watch,
                line=Line(sentry.tell),
                board=WorkBoard(clock=now),
                output=output,
                choose_transport=chooser(requests_in),
            )
            _ = tasks.start_soon(sentry.ordered, reloading.sessions)
            _ = tasks.start_soon(forwarded, reloading.hangups, requests_in)
            _ = tasks.start_soon(
                reload_on,
                requests_out,
                reloading.configuration,
                os.environ,
                Effects(
                    retune=partial(_retune_all, service.serving, reloading.rewatch, service.retune),
                    publish=bus.publish,
                    restarting=service.restarting,
                ),
            )
            with service.relaunch:
                await _lived(service, opening, tasks, there)
            tasks.cancel_scope.cancel()
        return Asleep(there=sentry.there) if sentry.asleep.is_set() else None


async def _lived(
    service: _Service,
    opening: Callable[[], AbstractAsyncContextManager[Switched[Transport]]],
    tasks: TaskGroup,
    there: frozenset[str],
) -> None:
    async with opening() as transports:
        tells_presence = transports.current.capabilities.tells_presence
        _ = tasks.start_soon(partial(service.sentry.watch, service.awake, tells_presence=tells_presence, there=there))
        if tells_presence:
            await service.live(transports)
            return
    logger.info("the transport tells nobody's presence: it is closed until aican session start")
    await service.sentry.woken.wait()
    async with opening() as transports:
        await service.live(transports)


@dataclass(frozen=True, slots=True, kw_only=True)
class Asleep:
    there: frozenset[str]


@dataclass(slots=True, kw_only=True)
class _Outcome:
    asleep: Asleep | None = None


async def _serve_reloading(
    converse: Converse,
    configuration: Configuration,
    there: frozenset[str],
    outcome: _Outcome,
    rewatch: Callable[[float], None],
) -> None:
    settings = configuration.loaded.settings
    with (
        anyio.open_signal_receiver(signal.SIGHUP) as hangups,
        anyio.open_signal_receiver(START, STOP) as sessions,
        written(bridge_pid_file()) as pid_file,
    ):
        _log_pid_file(pid_file)
        reloading = Reloading(configuration=configuration, hangups=hangups, sessions=sessions, rewatch=rewatch)
        async with ending_on_termination():
            outcome.asleep = await serve(converse, settings, language_pack(settings.language), reloading, there)


async def watched(converse: Converse, configuration: Configuration, there: frozenset[str]) -> Asleep | None:
    settings = configuration.loaded.settings
    outcome = _Outcome()
    async with reporting_errors(Bus(buffer=BUFFER).publish):
        with watching_crashes(crash_file_of(settings.log_file)) as watch:
            await watching_hangs(
                watch, settings.hang_after, partial(_serve_reloading, converse, configuration, there, outcome)
            )
    return outcome.asleep


class Options(Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.config: Path = default_config_file()


def config_file(arguments: list[str] | None) -> Path:
    parser = ArgumentParser(description="Talk by voice to the agent the bridge launches.")
    _ = parser.add_argument("--config", type=Path, help="the TOML settings file")
    return parser.parse_args(arguments, namespace=Options()).config


def _among(replace: Replace, there: frozenset[str]) -> Replace:
    def replaced(program: str, arguments: tuple[str, ...], environment: Environment, /) -> Never:
        return replace(program, arguments, {**environment, ASLEEP_AMONG: AMONG.dump_json(there).decode()})

    return replaced


def main(
    arguments: list[str] | None = None,
    replace: Replace = os.execvpe,
    talk: Converse = converse,
) -> None:
    path = config_file(arguments)
    file = read_config(path)
    settings = validated(file)
    if isinstance(settings, Refused):
        message = f"the settings of {path} are refused, so nothing started:\n{report(settings)}"
        raise SystemExit(message)
    configure_logging(settings.log_file, settings.log_retention, settings.logging)
    there = AMONG.validate_json(os.environ.get(ASLEEP_AMONG, "[]"))
    configuration = Configuration(path=path, loaded=Loaded(settings=settings, file=file))
    asleep = run_logged(watched, talk, configuration, there)
    if asleep is not None:
        logger.info("the bridge starts again, asleep, with nothing loaded")
        failure = launch_failure(path, os.environ, _among(replace, asleep.there))
        logger.error(failure)
        raise SystemExit(failure)
