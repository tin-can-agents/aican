import logging
import signal
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

import anyio
from aican_kernel import events
from aican_local_control.choices import AlreadyOn, Disallowed, KeptOn, SwitchedTo, TransportChoice

from aican.configuration.reload import (
    Loaded,
    Reloaded,
    Unreadable,
    keeps_adapter,
    read_settings,
    reloaded,
    taken,
    with_transport,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterable, Awaitable, Callable, Mapping

    from aican_kernel.adapter import Publish
    from anyio.abc import ObjectSendStream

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
            chosen = read if configuration.chosen is None else with_transport(read, configuration.chosen)
            reload = await _retuned(reloaded(running=running, loaded=chosen, environ=environ), running, effects.retune)
            _log(reload)
            await _taken(configuration, reload, effects)
            if reload.restart:
                effects.restarting(reload.restart)
        case _:
            assert_never(read)


async def _taken(configuration: Configuration, reload: Reloaded, effects: Effects) -> None:
    configuration.loaded = Loaded(settings=reload.settings, file=reload.file)
    if reload.applied:
        await effects.publish(events.Reloaded(changed=frozenset(reload.applied)))


@dataclass(frozen=True, slots=True, kw_only=True)
class Choice:
    transport: str
    answer: Callable[[TransportChoice], Awaitable[None]]


async def _switched(
    configuration: Configuration, asked: Loaded, environ: Mapping[str, str], effects: Effects
) -> Settings:
    running = configuration.loaded
    reload = await _retuned(reloaded(running=running, loaded=asked, environ=environ), running, effects.retune)
    await _taken(configuration, reload, effects)
    return reload.settings


async def _chosen(
    configuration: Configuration, name: str, environ: Mapping[str, str], effects: Effects
) -> TransportChoice:
    transport = configuration.loaded.settings.transport
    if name not in transport.allowed:
        reason = f"the transport {name} is refused: the running bridge allows only {', '.join(transport.allowed)}"
        return Disallowed(reason=reason)
    asked = with_transport(configuration.loaded, name)
    if keeps_adapter(transport, asked.settings.transport):
        return _kept_for_the_session(configuration, AlreadyOn(transport=name))
    taken = await _switched(configuration, asked, environ, effects)
    if not keeps_adapter(asked.settings.transport, taken.transport):
        reason = f"the transport {name} could not open: the bridge keeps {transport.adapter}, and its log says why"
        return KeptOn(reason=reason)
    return _kept_for_the_session(configuration, SwitchedTo(transport=name))


def _kept_for_the_session[Taken: AlreadyOn | SwitchedTo](configuration: Configuration, taken: Taken) -> Taken:
    configuration.chosen = taken.transport
    logger.info("the transport %s is chosen for this session", taken.transport)
    return taken


async def reload_on(
    requests: AsyncIterable[object], configuration: Configuration, environ: Mapping[str, str], effects: Effects
) -> None:
    async for request in requests:
        match request:
            case Choice(transport=name, answer=answer):
                chosen = await _chosen(configuration, name, environ, effects)
                with suppress(anyio.ClosedResourceError, anyio.BrokenResourceError):
                    await answer(chosen)
            case _:
                await _reload(configuration, environ, effects)


async def forwarded(hangups: AsyncIterable[object], requests: ObjectSendStream[object]) -> None:
    async for hangup in hangups:
        await requests.send(hangup)


def chooser(requests: ObjectSendStream[object]) -> Callable[[str], Awaitable[TransportChoice]]:
    async def choose(name: str) -> TransportChoice:
        answers_in, answers_out = anyio.create_memory_object_stream[TransportChoice](1)
        async with answers_in, answers_out:
            await requests.send(Choice(transport=name, answer=answers_in.send))
            return await answers_out.receive()

    return choose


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
