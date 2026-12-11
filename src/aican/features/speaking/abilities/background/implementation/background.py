import logging
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Final

import anyio

from aican.features.speaking.abilities.background.domain.reading import (
    Mode,
    Queue,
    alone,
    nothing_queued,
    over,
    passing,
    put_back,
    reordered,
    taken,
)
from aican.features.speaking.domain.audio import AudioRefused

if TYPE_CHECKING:
    from collections.abc import Callable

    from aican.features.speaking.abilities.background.domain.ports import Player, Source, Track
    from aican.features.speaking.abilities.background.domain.reading import Reading

logger = logging.getLogger(__name__)

SILENT_IN_A_ROW: Final = 3


def _key(track: Track) -> str:
    return track.key


@dataclass(slots=True, kw_only=True, eq=False)
class Reader[T: Track]:
    name: str
    source: Source[T]
    reading: Reading
    resumes: bool
    draw: Callable[[tuple[T, ...]], tuple[T, ...]]
    queue: Queue[T] = field(default_factory=lambda: Queue(whole=(), ahead=(), last=None))

    def give(self, tracks: tuple[T, ...]) -> None:
        self.queue = passing(self.queue, self.reading, tracks, self.draw, _key)

    def restart(self) -> None:
        tracks, self.queue = self.queue.whole, nothing_queued()
        self.give(tracks)

    def read(self, mode: Mode, *, repeat: bool) -> None:
        if mode is not self.reading.mode:
            self.queue = reordered(self.queue, mode, self.draw, _key)
        self.reading = replace(self.reading, mode=mode, repeat=repeat)

    def picks_up(self) -> bool:
        live = self.queue.last is not None and self.queue.last.live
        return self.resumes and alone(self.queue) and not live

    def cut(self) -> None:
        self.queue = put_back(self.queue)

    def _over(self) -> bool:
        live = self.queue.last is not None and self.queue.last.live
        return not live and over(self.queue, self.reading)

    async def _pass(self) -> AudioRefused | None:
        match await self.source.tracks():
            case AudioRefused() as refused:
                return refused
            case ():
                return AudioRefused(reason="nothing to play")
            case tracks:
                self.give(tracks)
                return None

    async def next(self) -> tuple[T] | AudioRefused | None:
        if not self.queue.ahead:
            if self._over():
                self.queue = replace(self.queue, whole=())
                return None
            refused = await self._pass()
            if refused is not None:
                return refused
        self.queue = taken(self.queue)
        return None if self.queue.last is None else (self.queue.last,)


@dataclass(slots=True, kw_only=True)
class Background[T: Track]:
    player: Player[T]
    defaults: dict[str, Reader[T]] = field(default_factory=dict[str, Reader[T]])
    held: Reader[T] | None = field(default=None, init=False)
    holder: str | None = field(default=None, init=False)
    listened: Reader[T] | None = field(default=None, init=False)
    stopped: Reader[T] | None = field(default=None, init=False)
    playing: Reader[T] | None = field(default=None, init=False)
    changed: anyio.Event = field(default_factory=anyio.Event, init=False)
    resting: anyio.Event | None = field(default=None, init=False)

    @property
    def wanted(self) -> Reader[T] | None:
        return self.listened or self.held

    def _settle(self) -> None:
        if self.wanted is not self.playing:
            self.changed.set()

    def renew(self, name: str, reader: Reader[T] | None) -> None:
        _ = self.defaults.pop(name, None)
        if reader is not None:
            self.defaults[name] = reader

    def hold(self, name: str) -> None:
        self.holder, self.held = name, self.defaults.get(name)
        self._settle()

    def release(self, name: str) -> None:
        if self.holder == name:
            self.holder, self.held = None, None
        self._settle()

    def _wake(self) -> None:
        if self.resting is not None:
            resting, self.resting = self.resting, None
            resting.set()

    def listen(self, reader: Reader[T]) -> None:
        self._wake()
        self.listened, self.stopped = reader, None
        self._settle()

    def stop(self) -> bool:
        if self.listened is None:
            return False
        self._wake()
        self.stopped, self.listened = self.listened, None
        self._settle()
        return True

    async def pause(self) -> bool:
        if self.listened is None or self.resting is not None:
            return False
        self.resting = anyio.Event()
        await self.player.pause()
        return True

    async def resume(self) -> bool:
        if self.resting is not None:
            await self.player.resume()
            self._wake()
            return True
        if self.listened is not None or self.stopped is None:
            return False
        self.stopped.restart()
        self.listen(self.stopped)
        return True

    async def _rested(self) -> None:
        while self.resting is not None:
            await self.resting.wait()

    async def _next(self, reader: Reader[T]) -> T | None:
        match await reader.next():
            case None:
                return None
            case AudioRefused(reason=reason):
                logger.warning("%s silent: %s", reader.name, reason)
                return None
            case given:
                logger.info("%s plays %s", reader.name, given[0].label)
                return given[0]

    async def _heard(self, reader: Reader[T], track: T, *, rising: bool) -> bool:
        await self._rested()
        picks_up = reader.picks_up()
        try:
            ended = await self.player.play(track, rising=rising, resumed=picks_up)
        except anyio.get_cancelled_exc_class():
            if picks_up:
                reader.cut()
            raise
        if not ended.heard:
            logger.warning("%s: %s gave no sound: %s", reader.name, track.label, ended.reason or "it is empty")
        elif ended.reason is not None:
            logger.warning("%s cut short: %s: %s", reader.name, track.label, ended.reason)
        return ended.heard

    async def _play(self, reader: Reader[T]) -> None:
        rising, silent = True, 0
        while silent < SILENT_IN_A_ROW and (track := await self._next(reader)) is not None:
            silent = 0 if await self._heard(reader, track, rising=rising) else silent + 1
            rising = False
        if self.listened is reader:
            logger.info("%s is over", reader.name)
            _ = self.stop()

    async def run(self) -> None:
        while True:
            self.changed, self.playing = anyio.Event(), self.wanted
            async with anyio.create_task_group() as tasks:
                if self.playing is not None:
                    _ = tasks.start_soon(self._play, self.playing)
                await self.changed.wait()
                tasks.cancel_scope.cancel()
            if self.playing is not None:
                logger.info("%s stopped", self.playing.name)
