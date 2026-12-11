from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import anyio
from aican_audio.pcm import SAMPLE_BYTES, ramp
from aican_player.track import RATE, Ended

from aican_player_builtin.implementation.ffmpeg.decoding import Broken, decoded

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterator

    from aican_player.ports import Output, Player
    from aican_player.track import Fades, Track

CHUNK: Final = 1.0
HELD_BACK: Final = 2
KEPT: Final = 4

type Frames = Iterator[bytes | Broken]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Read:
    pcm: bytes
    ended: bool
    reason: str | None


def _read(frames: Frames, size: int) -> _Read:
    pcm = bytearray()
    for frame in frames:
        if isinstance(frame, Broken):
            return _Read(pcm=bytes(pcm), ended=True, reason=frame.reason)
        pcm += frame
        if len(pcm) >= size:
            return _Read(pcm=bytes(pcm), ended=False, reason=None)
    return _Read(pcm=bytes(pcm), ended=True, reason=None)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Left:
    track: Track
    at: float


@dataclass(slots=True, kw_only=True)
class _Reading:
    track: Track
    start: float
    frames: Frames
    decoded: int = 0
    ahead: bytes = b""
    sent: bytes = b""
    ended: bool = False
    heard: bool = False
    reason: str | None = None

    async def fill(self, size: int) -> None:
        if len(self.ahead) >= size or self.ended:
            return
        frames, missing = self.frames, size - len(self.ahead)
        read = await anyio.to_thread.run_sync(_read, frames, missing, abandon_on_cancel=True)
        if frames is self.frames:
            self.ahead += read.pcm
            self.decoded += len(read.pcm)
            self.ended, self.reason = read.ended, read.reason
            self.heard = self.heard or bool(read.pcm)

    def split(self, size: int) -> bytes:
        piece, self.ahead = self.ahead[:size], self.ahead[size:]
        return piece

    def keep(self, piece: bytes, size: int) -> None:
        self.sent = (self.sent + piece)[-size:]

    def take_back(self, size: int) -> None:
        self.ahead = self.sent[len(self.sent) - min(size, len(self.sent)) :] + self.ahead
        self.sent = b""

    def position(self, rate: int) -> float:
        return self.start + (self.decoded - len(self.ahead)) / (rate * SAMPLE_BYTES)

    def reopen(self, frames: Frames) -> None:
        self.frames, self.ahead, self.ended, self.reason = frames, b"", False, None


@dataclass(slots=True, kw_only=True)
class FfmpegPlayer:
    output: Output
    fades: Callable[[], Fades]
    decode: Callable[[Track, float], Frames] = decoded
    sleep: Callable[[float], Awaitable[None]] = field(default=anyio.sleep)
    rate: int = RATE
    chunk: float = CHUNK
    reading: _Reading | None = field(default=None, init=False)
    left: _Left | None = field(default=None, init=False)
    waiting: anyio.Event | None = field(default=None, init=False)

    def _size(self, seconds: float) -> int:
        return round(self.rate * seconds) * SAMPLE_BYTES

    def _opened(self, track: Track, start: float) -> Frames:
        return self.output.treated(self.decode(track, start))

    def _taken_up(self, track: Track) -> float:
        left, self.left = self.left, None
        return left.at if left is not None and left.track == track else 0.0

    async def play(self, track: Track, /, *, rising: bool, resumed: bool) -> Ended:
        start = self._taken_up(track) if resumed else 0.0
        reading = _Reading(track=track, start=start, frames=self._opened(track, start))
        self.reading, self.waiting = reading, None
        try:
            return await self._played(reading, rising=rising)
        except anyio.get_cancelled_exc_class():
            if self.waiting is None:
                self._fall(reading)
            if resumed:
                self.left = _Left(track=track, at=reading.position(self.rate))
            raise
        finally:
            self.reading = None

    async def pause(self) -> None:
        await anyio.lowlevel.checkpoint()
        if self.reading is None or self.waiting is not None:
            return
        self.waiting = anyio.Event()
        self._fall(self.reading)
        if self.reading.track.live:
            self.reading.reopen(self._opened(self.reading.track, 0.0))

    async def resume(self) -> None:
        await anyio.lowlevel.checkpoint()
        if self.waiting is not None:
            waiting, self.waiting = self.waiting, None
            waiting.set()

    def _send(self, reading: _Reading, pcm: bytes) -> None:
        if pcm:
            self.output.play(pcm)
            reading.keep(pcm, self._size(self.chunk) * KEPT)

    def _fall(self, reading: _Reading) -> None:
        reading.take_back(self.output.queued())
        self.output.stop()
        tail = reading.split(self._size(self.fades().fall))
        if tail:
            self.output.play(ramp(tail, 1.0, 0.0))

    async def _piece(self, reading: _Reading, seconds: float) -> bytes:
        size = self._size(seconds)
        if self.waiting is None:
            await reading.fill(size + self._size(self.fades().fall))
        return reading.split(size) if self.waiting is None else b""

    async def _rise(self, reading: _Reading) -> None:
        piece = await self._piece(reading, self.fades().rise)
        if piece:
            self._send(reading, ramp(piece, 0.0, 1.0))

    async def _steady(self, reading: _Reading) -> None:
        self._send(reading, await self._piece(reading, self.chunk))
        while piece := await self._piece(reading, self.chunk):
            self._send(reading, piece)
            await self._paced(reading)

    async def _paced(self, reading: _Reading) -> None:
        await self.sleep(self.chunk)
        while self.output.queued() > HELD_BACK * self._size(self.chunk):
            if reading.track.live:
                _ = await self._piece(reading, self.chunk)
            await self.sleep(self.chunk)

    async def _played(self, reading: _Reading, *, rising: bool) -> Ended:
        if rising:
            await self._rise(reading)
        await self._steady(reading)
        while self.waiting is not None:
            await self.waiting.wait()
            await self._rise(reading)
            await self._steady(reading)
        return Ended(heard=reading.heard, reason=reading.reason)


@dataclass(frozen=True, slots=True)
class FfmpegPlayers:
    def player(self, output: Output, fades: Callable[[], Fades], /) -> Player:
        return FfmpegPlayer(output=output, fades=fades)
