from array import array
from collections import deque
from typing import Final

from aican_transport.audio import BLOCK, RATE, WIDTH
from aican_transport.received import Frame, Overrun, Received, Speaker, Underrun

SAMPLE: Final = 4
MICROPHONE: Final = Speaker(id="microphone", name="Microphone")
_WRAP: Final = 2**32
_LONGEST_GAP: Final = RATE * 60
_SCALE: Final = 2**15
_HIGHEST: Final = 2**15 - 1


def to_pcm(floats: bytes) -> bytes:
    samples = array("f", floats)
    return array("h", (min(max(round(each * _SCALE), -_SCALE), _HIGHEST) for each in samples)).tobytes()


def to_floats(pcm: bytes) -> bytes:
    return array("f", (each / _SCALE for each in array("h", pcm))).tobytes()


class Playback:
    def __init__(self) -> None:
        self._chunks: deque[tuple[int, bytes]] = deque()
        self._rest: tuple[int, bytes] = (0, b"")
        self._pushed: int = 0
        self._taken: int = 0
        self._floor: int = 0

    @property
    def level(self) -> int:
        return (self._pushed - max(self._taken, self._floor)) // SAMPLE

    def put(self, floats: bytes) -> None:
        self._chunks.append((self._pushed, floats))
        self._pushed += len(floats)

    def discard(self) -> None:
        self._floor = self._pushed

    def take(self, samples: int) -> bytes:
        size = samples * SAMPLE
        taken = bytearray()
        while len(taken) < size and (self._rest[1] or self._chunks):
            start, data = self._rest if self._rest[1] else self._chunks.popleft()
            skipped = min(max(self._floor - start, 0), len(data))
            part = data[skipped : skipped + size - len(taken)]
            taken += part
            end = start + skipped + len(part)
            self._rest = (end, data[skipped + len(part) :])
            self._taken = end
        return bytes(taken)


class Position:
    def __init__(self) -> None:
        self._frame: int | None = None
        self._period: int = 0
        self._samples: int = 0

    def of(self, frame: int, period: int) -> int:
        if self._frame is not None:
            passed = (frame - self._frame) % _WRAP
            self._samples += passed if passed <= _LONGEST_GAP else self._period
        self._frame, self._period = frame, period
        return self._samples


class Capture:
    def __init__(self) -> None:
        self._pcm: bytearray = bytearray()
        self._position: int = 0

    def frame(self, pcm: bytes, *, position: int, at: float, rate: int) -> Frame | None:
        if position != self._position + len(self._pcm) // WIDTH:
            self._pcm.clear()
            self._position = position
        held = len(self._pcm) // WIDTH
        self._pcm += pcm
        whole = len(self._pcm) // WIDTH // BLOCK * BLOCK
        if not whole:
            return None
        frame = Frame(
            pcm=bytes(self._pcm[: whole * WIDTH]),
            at=at - held / rate,
            position=self._position,
            speaker=MICROPHONE,
        )
        del self._pcm[: whole * WIDTH]
        self._position += whole
        return frame


class Inbox:
    def __init__(self, bound: int) -> None:
        self._frames: deque[Frame] = deque()
        self._bound: int = bound
        self._dropped: int = 0
        self._missed: int = 0

    def put(self, frame: Frame) -> None:
        if len(self._frames) == self._bound:
            self._dropped += len(self._frames.popleft().pcm) // WIDTH
        self._frames.append(frame)

    def miss(self, samples: int) -> None:
        self._missed += samples

    def take(self) -> Received | None:
        if self._dropped:
            dropped, self._dropped = self._dropped, 0
            return Overrun(dropped=dropped)
        if self._missed:
            missed, self._missed = self._missed, 0
            return Underrun(missed=missed)
        return self._frames.popleft() if self._frames else None
