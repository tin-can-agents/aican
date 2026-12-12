import logging
import signal
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

import anyio
from aican_kernel import events

from aican.configuration.reload import Loaded, Reloaded, Unreadable, read_settings, reloaded, taken

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterable, Awaitable, Callable, Mapping

    from aican_kernel.adapter import Publish

    from aican.configuration.reload import Configuration
    from aican.configuration.settings import Settings

logger = logging.getLogger(__name__)


def _log(reload: Reloaded) -> None:
    if reload.applied:
        logger.info("settings reloaded: applied %s", ", ".join(reload.applied))
    if reload.refused:
        logger.warning("settings reloaded: %s refused, the running values are kept", ", ".join(reload.refused))
    if reload.restart:
        logger.warning("settings reloaded: a restart is needed for %s", ", ".join(reload.restart))
    if reload.not_allowed is not None:
        logger.warning(
            (
                "settings reloaded: the transport %s is refused, the running one is kept: the bridge was launched "
                "for %s only, and launches those of transport.allowed at its next start or sleep"
            ),
            reload.not_allowed.transport,
            ", ".join(reload.not_allowed.allowed),
        )
    for each in reload.overridden:
        logger.warning(
            "settings reloaded: %s is set by %s, which wins over the file and keeps it until a restart",
            each.key,
            each.variable,
        )
    if not (reload.applied or reload.refused or reload.restart or reload.overridden):
        logger.info("settings reloaded: nothing changed")


async def _retuned(reload: Reloaded, running: Loaded, retune: Callable[[Settings], Awaitable[Settings]]) -> Reloaded:
    if not reload.applied:
        return reload
    return taken(reload, running=running.settings, settings=await retune(reload.settings))


@dataclass(frozen=True, slots=True, kw_only=True)
class Effects:
    retune: Callable[[Settings], Awaitable[Settings]]
    publish: Publish
    restarting: Callable[[tuple[str, ...]], None]


async def _reload(configuration: Configuration, environ: Mapping[str, str], effects: Effects) -> None:
    logger.info("reloading the settings from %s", configuration.path)
    running = configuration.loaded
    read = await anyio.to_thread.run_sync(read_settings, configuration.path)
    match read:
        case Unreadable(reason=reason):
            logger.warning("settings not reloaded, the running ones are kept: %s", reason)
        case Loaded():
            reload = await _retuned(reloaded(running=running, loaded=read, environ=environ), running, effects.retune)
            _log(reload)
            configuration.loaded = Loaded(settings=reload.settings, file=reload.file)
            if reload.applied:
                await effects.publish(events.Reloaded(changed=frozenset(reload.applied)))
            if reload.restart:
                effects.restarting(reload.restart)
        case _:
            assert_never(read)


async def reload_on(
    hangups: AsyncIterable[object], configuration: Configuration, environ: Mapping[str, str], effects: Effects
) -> None:
    async for _ in hangups:
        await _reload(configuration, environ, effects)


async def _end_on(terminations: AsyncIterable[object], scope: anyio.CancelScope) -> None:
    async for _ in terminations:
        logger.info("termination asked: the bridge ends")
        scope.cancel()


@asynccontextmanager
async def ending_on_termination() -> AsyncGenerator[None]:
    with anyio.open_signal_receiver(signal.SIGTERM) as terminations:
        async with anyio.create_task_group() as serving, anyio.create_task_group() as watching:
            _ = watching.start_soon(_end_on, terminations, serving.cancel_scope)
            yield
            watching.cancel_scope.cancel()
