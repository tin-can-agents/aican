import logging
import math
import os
import signal
import sysconfig
from argparse import ArgumentParser, Namespace
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, assert_never, cast

import anyio
from aican_kernel.adapter import Context
from aican_kernel.bus import Bus

from aican.configuration.language import LanguagePack, language_pack
from aican.configuration.log_config import logging_of, reapply_logging
from aican.configuration.reload import Configuration, Loaded, kept_logging, logging_changed
from aican.configuration.sections import Refused, report, validated
from aican.configuration.settings import Settings, default_config_file, history_directory, read_config
from aican.entrypoints.commands.reload import pid_file as bridge_pid_file
from aican.entrypoints.conversation.agent_output import opened_agent_output
from aican.entrypoints.conversation.assistant import (
    ASSISTANT,
    Asking,
    Line,
    Spoken,
    accepted_tools,
    bridge_of,
    for_a_new_call,
    opened_assistant,
)
from aican.entrypoints.conversation.updates import AssistantSide
from aican.entrypoints.crashes import crash_file_of, watching_crashes, watching_hangs
from aican.entrypoints.error_reporting import reporting_errors
from aican.entrypoints.hangup import ending_on_termination, reload_on
from aican.entrypoints.lifecycle import published, watching
from aican.entrypoints.logs import configure_logging, run_logged
from aican.entrypoints.speaking.audio_source import CLIP_SOURCE, location_of, opened_clips
from aican.entrypoints.speaking.listening import ListeningDesk
from aican.entrypoints.speaking.speech import SPEECH_SYNTHESIS
from aican.entrypoints.transport import TRANSPORT, opened_transport
from aican.entrypoints.voice import Wiring, converse
from aican.features.conversation.abilities.hold_conversation.domain.assistant import SessionUpdate
from aican.features.conversation.abilities.hold_conversation.implementation.work_board import WorkBoard
from aican.features.conversation.domain.board import EMPTY_BOARD
from aican.features.speaking.abilities.play_clip.implementation.clip_file import check_clip
from aican.libraries.pid_file.pid_file import Taken, Written, written

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Awaitable, Callable

    from aican_assistant import ports
    from anyio.abc import TaskGroup, TaskStatus
    from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

    from aican.entrypoints.lifecycle import Watch
    from aican.entrypoints.voice import Conversing
    from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
    from aican.features.conversation.abilities.hold_conversation.domain.ports import Assistant
    from aican.features.speaking.abilities.play_clip.domain.ports import Clips

logger = logging.getLogger(__name__)

type Retune = Callable[[Settings], Awaitable[Settings]]

BUFFER = 16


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
    reloading: Reloading
    wiring: Wiring
    updates_in: MemoryObjectSendStream[SessionUpdate]
    updates_out: MemoryObjectReceiveStream[SessionUpdate]
    voice_watch: Watch
    tasks: TaskGroup
    line: Line
    board: WorkBoard
    output: Callable[[ports.AgentOutput], None]
    conversing: Conversing | None = None

    def _bridge(self, greeted: anyio.Event) -> ports.Bridge:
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
                check_clip=_clip_check(self.wiring.clips),
                listen=self.wiring.listening.listen,
                control_listening=self.wiring.listening.control,
                output=self.output,
            ),
            self.updates_in.send,
            accepted_tools(
                settings, scripts=Path(sysconfig.get_path("scripts")), config=self.reloading.configuration.path
            ),
        )

    async def _started(self, peer: ports.AssistantPeer) -> Conversing:
        side = AssistantSide(
            assistant=Logged(assistant=self.line),
            updates=self.updates_out,
            board=self.board,
            tool_refusal=self.line,
            unanswered_after=peer.unanswered_after,
            attributes=peer.attributes,
        )

        async def conversing(*, task_status: TaskStatus[Conversing]) -> None:
            await self.converse(self.serving.settings, self.language, side, self.wiring, task_status=task_status)

        started = cast("Conversing", await self.tasks.start(conversing))
        _ = self.tasks.start_soon(
            reload_on,
            self.reloading.hangups,
            self.reloading.configuration,
            os.environ,
            partial(_retune_all, self.serving, self.reloading.rewatch, started.retune),
            self.wiring.bus.publish,
        )
        return started

    async def conversation(self) -> None:
        publish = self.wiring.bus.publish
        greeted = anyio.Event()
        self.board.board = EMPTY_BOARD
        async with published(ASSISTANT, opened_assistant(self.serving.settings.assistant, publish), publish) as peer:

            async def talk_to(assistant: ports.Assistant) -> None:
                self.line.take(Spoken(assistant=assistant), peer.tool_refusal)
                try:
                    if self.conversing is None:
                        self.conversing = await self._started(peer)
                    await self.conversing.started()
                    greeted.set()
                    await anyio.sleep_forever()
                finally:
                    self.line.free()

            bridge = self._bridge(greeted)
            await peer.serve(bridge if self.conversing is None else for_a_new_call(bridge), talk_to)
        if self.conversing is not None:
            await self.conversing.ended()


async def serve(converse: Converse, settings: Settings, language: LanguagePack, reloading: Reloading) -> None:
    updates_in, updates_out = anyio.create_memory_object_stream[SessionUpdate](math.inf)
    bus = Bus(buffer=BUFFER)
    context = Context(brick=TRANSPORT, clock=anyio.current_time, publish=bus.publish)
    line = Line()

    async with (
        updates_in,
        updates_out,
        opened_agent_output(settings.agent_output, history_directory(), now, bus.publish) as output,
        watching(bus, SPEECH_SYNTHESIS) as voice_watch,
        published(TRANSPORT, opened_transport(settings.transport, context), bus.publish) as transport,
        published(
            CLIP_SOURCE,
            opened_clips(
                settings.clips.source, Context(brick=CLIP_SOURCE, clock=anyio.current_time, publish=bus.publish)
            ),
            bus.publish,
        ) as clips,
        anyio.create_task_group() as tasks,
    ):
        service = _Service(
            converse=converse,
            serving=_Serving(settings=settings),
            language=language,
            reloading=reloading,
            wiring=Wiring(transport=transport, called=line.call, bus=bus, clips=clips, listening=ListeningDesk()),
            updates_in=updates_in,
            updates_out=updates_out,
            voice_watch=voice_watch,
            tasks=tasks,
            line=line,
            board=WorkBoard(clock=now),
            output=output,
        )
        await line.held(service.conversation)
        tasks.cancel_scope.cancel()


async def _serve_reloading(converse: Converse, configuration: Configuration, rewatch: Callable[[float], None]) -> None:
    settings = configuration.loaded.settings
    with anyio.open_signal_receiver(signal.SIGHUP) as hangups, written(bridge_pid_file()) as pid_file:
        _log_pid_file(pid_file)
        reloading = Reloading(configuration=configuration, hangups=hangups, rewatch=rewatch)
        async with ending_on_termination():
            await serve(converse, settings, language_pack(settings.language), reloading)


async def watched(converse: Converse, configuration: Configuration) -> None:
    settings = configuration.loaded.settings
    async with reporting_errors(Bus(buffer=BUFFER).publish):
        with watching_crashes(crash_file_of(settings.log_file)) as watch:
            await watching_hangs(watch, settings.hang_after, partial(_serve_reloading, converse, configuration))


class Options(Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.config: Path = default_config_file()


def config_file(arguments: list[str] | None) -> Path:
    parser = ArgumentParser(description="Talk by voice to the agent the bridge launches.")
    _ = parser.add_argument("--config", type=Path, help="the TOML settings file")
    return parser.parse_args(arguments, namespace=Options()).config


def main(arguments: list[str] | None = None) -> None:
    path = config_file(arguments)
    file = read_config(path)
    settings = validated(file)
    if isinstance(settings, Refused):
        message = f"the settings of {path} are refused, so nothing started:\n{report(settings)}"
        raise SystemExit(message)
    configure_logging(settings.log_file, settings.log_retention, settings.logging)
    run_logged(watched, converse, Configuration(path=path, loaded=Loaded(settings=settings, file=file)))
