import logging
import secrets
from typing import TYPE_CHECKING

import anyio

from aican.entrypoints.control.tools import declared_tools, waiting_notice
from aican.features.conversation.domain.turn_taking import (
    AgentFailed,
    Asked,
    ConversationEnded,
    LeaveAsked,
    VoiceFailed,
    VoiceLoading,
    VoiceReady,
)
from aican.features.speaking.domain.text import sentences_of

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aican.entrypoints.lifecycle import Watch
    from aican.entrypoints.pipeline import Tunable

logger = logging.getLogger(__name__)


async def _loading(tunable: Tunable, *, said: bool) -> None:
    if not tunable.kit.sides.voice_watch.given_up:
        logger.info("the speech server is loading: what is heard is dropped until it is ready")
        await tunable.events.send(VoiceLoading(said=said))


async def call_started(tunable: Tunable) -> None:
    kit, running = tunable.kit, tunable.running
    greeting = secrets.choice(kit.language.greetings)
    kit.pipeline.before_the_agent.acknowledging.current.said(greeting)
    watch = kit.sides.voice_watch
    said, running.said_to_start = running.said_to_start, False
    if not await watch.settled() or said:
        await _loading(tunable, said=said)
    if not await watch.until_ready_or_given_up():
        logger.warning("the speech server could not start: what is heard is dropped until it is ready")
        await tunable.events.send(VoiceFailed())
    await watch.until_ready()
    running.voice_ready = True
    logger.info("the speech server is ready: what is heard is taken from now on")
    await tunable.events.send(VoiceReady(sentences=sentences_of(kit.language.voice_ready)))
    notice = waiting_notice(running.settings.command_sheets, declared_tools(running.settings), kit.language)
    if notice:
        logger.info("told when greeting: %s", notice)
    await tunable.events.send(Asked(sentences=(*sentences_of(greeting), *sentences_of(notice)), ending=False))
    voices = kit.pipeline.after_the_agent.voices
    if not voices.ready:
        voices.ready = True
        _ = tunable.tasks.start_soon(kit.pipeline.after_the_agent.revoicing.taken)


async def voice_followed(watch: Watch, tell: Callable[[str], Awaitable[None]], back: str) -> None:
    while True:
        await watch.until_lost()
        logger.warning("the speech server no longer answers: the agent's replies are refused until it is back")
        await watch.until_ready()
        logger.info("the speech server is back: the agent is told")
        await tell(back)


async def call_ended(tunable: Tunable) -> None:
    tunable.running.voice_ready = False
    _ = tunable.kit.pipeline.audio_out.music.background.stop()
    await tunable.events.send(ConversationEnded())


async def call_failed(tunable: Tunable) -> None:
    await tunable.events.send(AgentFailed())


async def call_left(tunable: Tunable) -> None:
    await tunable.events.send(LeaveAsked(at=anyio.current_time()))
