import logging
import math
import os
import signal
import sys
import sysconfig
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, assert_never, cast

import anyio
from aican_kernel.adapter import Context
from aican_kernel.bus import Bus

from aican.configuration.language import LanguagePack, language_pack
from aican.configuration.log_config import logging_of, reapply_logging
from aican.configuration.reload import Configuration, Loaded, kept_logging, logging_changed
from aican.configuration.sections import Refused, report, validated
from aican.configuration.settings import Settings, read_config
from aican.entrypoints.arguments import config_file
from aican.entrypoints.assistant import ASSISTANT, Asking, Spoken, accepted_tools, bridge_of, opened_assistant
from aican.entrypoints.audio_source import CLIP_SOURCE, location_of, opened_clips
from aican.entrypoints.crashes import crash_file_of, watching_crashes, watching_hangs
from aican.entrypoints.error_reporting import reporting_errors
from aican.entrypoints.hangup import ending_on_termination, reload_on
from aican.entrypoints.lifecycle import published, watching
from aican.entrypoints.logs import configure_logging, run_logged
from aican.entrypoints.reload import pid_file as bridge_pid_file
from aican.entrypoints.speech import SPEECH_SYNTHESIS
from aican.entrypoints.transport import TRANSPORT, opened_transport
from aican.entrypoints.voice import AssistantSide, Retune, Wiring, converse
from aican.features.conversation.abilities.hold_conversation.domain.assistant import SessionUpdate
from aican.features.conversation.abilities.hold_conversation.implementation.work_board import WorkBoard
from aican.features.speaking.abilities.play_clip.implementation.clip_file import check_clip
from aican.libraries.pid_file.pid_file import Taken, Written, written

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Awaitable, Callable

    from aican_assistant import ports
    from aican_audio_source.ports import AudioSource
    from anyio.abc import TaskStatus

    from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
    from aican.features.conversation.abilities.hold_conversation.domain.ports import Assistant

logger = logging.getLogger(__name__)

BUFFER = 16


def now() -> datetime:
    return datetime.now().astimezone()


def _clip_check(source: AudioSource) -> Callable[[str], Awaitable[None]]:
    async def check(path: str) -> None:
        await anyio.to_thread.run_sync(partial(check_clip, path, source=source))

    return check


@dataclass(frozen=True, slots=True, kw_only=True)
class _Logged:
    assistant: Assistant
    board: WorkBoard

    async def prompt(self, prompt: Prompt) -> None:
        logger.info("forwarded %r%s", prompt.text, " after an interruption" if prompt.interrupted else "")
        self.board.forwarded()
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
class _Reloading:
    configuration: Configuration
    hangups: AsyncIterable[object]
    rewatch: Callable[[float], None]


@dataclass(slots=True, kw_only=True)
class _Serving:
    settings: Settings


def _relogged(running: Settings, settings: Settings) -> Settings:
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
    serving: _Serving, rewatch: Callable[[float], None], retune: Retune, settings: Settings
) -> Settings:
    logged = _relogged(serving.settings, settings)
    rewatch(logged.hang_after)
    serving.settings = await retune(logged)
    return serving.settings


async def serve(settings: Settings, language: LanguagePack, reloading: _Reloading) -> None:
    updates_in, updates_out = anyio.create_memory_object_stream[SessionUpdate](math.inf)
    board = WorkBoard(clock=now)
    bus = Bus(buffer=BUFFER)
    context = Context(brick=TRANSPORT, clock=anyio.current_time, publish=bus.publish)
    serving = _Serving(settings=settings)

    async with (
        updates_in,
        updates_out,
        watching(bus, SPEECH_SYNTHESIS) as voice_watch,
        published(TRANSPORT, opened_transport(settings.transport, context), bus.publish) as transport,
        published(
            CLIP_SOURCE,
            opened_clips(
                settings.clips.source, Context(brick=CLIP_SOURCE, clock=anyio.current_time, publish=bus.publish)
            ),
            bus.publish,
        ) as clips,
        published(ASSISTANT, opened_assistant(settings.assistant, bus.publish), bus.publish) as peer,
    ):
        bridge = bridge_of(
            language,
            location_of(settings.clips.source),
            Asking(
                board=board.report,
                voice_ready=voice_watch.is_ready,
                until_voice_ready=voice_watch.until_ready,
                check_clip=_clip_check(clips),
            ),
            updates_in.send,
            accepted_tools(settings, scripts=Path(sysconfig.get_path("scripts")), config=reloading.configuration.path),
        )

        async def talk_to(assistant: ports.Assistant) -> None:
            side = AssistantSide(
                assistant=_Logged(assistant=Spoken(assistant=assistant), board=board),
                updates=updates_out,
                board=board,
                tool_refusal=peer.tool_refusal,
                unanswered_after=peer.unanswered_after,
                attributes=peer.attributes,
            )
            async with anyio.create_task_group() as tasks:

                async def conversing(*, task_status: TaskStatus[Retune]) -> None:
                    await converse(
                        settings,
                        language,
                        side,
                        Wiring(transport=transport, bus=bus, clips=clips),
                        task_status=task_status,
                    )
                    tasks.cancel_scope.cancel()

                retune = cast("Retune", await tasks.start(conversing))
                _ = tasks.start_soon(
                    reload_on,
                    reloading.hangups,
                    reloading.configuration,
                    os.environ,
                    partial(_retune_all, serving, reloading.rewatch, retune),
                    bus.publish,
                )

        await peer.serve(bridge, talk_to)


async def _serve_reloading(
    settings: Settings, language: LanguagePack, path: Path, file: dict[str, object], rewatch: Callable[[float], None]
) -> None:
    with anyio.open_signal_receiver(signal.SIGHUP) as hangups, written(bridge_pid_file()) as pid_file:
        _log_pid_file(pid_file)
        configuration = Configuration(path=path, loaded=Loaded(settings=settings, file=file))
        async with ending_on_termination():
            await serve(settings, language, _Reloading(configuration=configuration, hangups=hangups, rewatch=rewatch))


async def _watched(settings: Settings, path: Path, file: dict[str, object]) -> None:
    async with reporting_errors(Bus(buffer=BUFFER).publish):
        with watching_crashes(crash_file_of(settings.log_file)) as watch:
            await watching_hangs(
                watch,
                settings.hang_after,
                partial(_serve_reloading, settings, language_pack(settings.language), path, file),
            )


def main() -> None:
    path = config_file("Talk by voice to the agent the bridge launches.", sys.argv[1:])
    file = read_config(path)
    settings = validated(file)
    if isinstance(settings, Refused):
        message = f"the settings of {path} are refused, so nothing started:\n{report(settings)}"
        raise SystemExit(message)
    configure_logging(settings.log_file, settings.log_retention, settings.logging)
    run_logged(_watched, settings, path, file)
