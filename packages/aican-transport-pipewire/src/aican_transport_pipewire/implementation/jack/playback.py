from collections import deque

from aican_transport_pipewire.domain.samples import SAMPLE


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
