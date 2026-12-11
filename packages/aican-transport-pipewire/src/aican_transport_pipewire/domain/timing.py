from aican_transport.audio import BLOCK, RATE

from aican_transport_pipewire.domain.position import WRAP


def started(now: float, *, frame_time: int, frame: int) -> float:
    return now - (frame_time - frame) % WRAP / RATE


def samples_wanted(*, period: int, buffer: int, level: int) -> int:
    short = period + buffer * RATE // 1000 - level
    return max(0, -(-short // BLOCK) * BLOCK)
