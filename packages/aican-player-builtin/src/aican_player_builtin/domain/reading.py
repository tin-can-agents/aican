from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aican_player.track import Track


@dataclass(frozen=True, slots=True, kw_only=True)
class Read:
    pcm: bytes
    ended: bool
    reason: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Reading:
    track: Track
    start: float
    opening: int
    decoded: int
    ahead: bytes
    sent: bytes
    ended: bool
    heard: bool
    reason: str | None


def opened(track: Track, start: float) -> Reading:
    return Reading(
        track=track,
        start=start,
        opening=0,
        decoded=0,
        ahead=b"",
        sent=b"",
        ended=False,
        heard=False,
        reason=None,
    )


def wanted(reading: Reading, size: int) -> int:
    return 0 if reading.ended else max(size - len(reading.ahead), 0)


def filled(reading: Reading, read: Read, opening: int) -> Reading:
    if opening != reading.opening:
        return reading
    return replace(
        reading,
        ahead=reading.ahead + read.pcm,
        decoded=reading.decoded + len(read.pcm),
        ended=read.ended,
        reason=read.reason,
        heard=reading.heard or bool(read.pcm),
    )


def split(reading: Reading, size: int) -> tuple[Reading, bytes]:
    return replace(reading, ahead=reading.ahead[size:]), reading.ahead[:size]


def kept(reading: Reading, piece: bytes, size: int) -> Reading:
    return replace(reading, sent=(reading.sent + piece)[-size:])


def taken_back(reading: Reading, size: int) -> Reading:
    back = reading.sent[max(len(reading.sent) - size, 0) :]
    return replace(reading, ahead=back + reading.ahead, sent=b"")


def position(reading: Reading, per_second: int) -> float:
    return reading.start + (reading.decoded - len(reading.ahead)) / per_second


def reopened(reading: Reading) -> Reading:
    return replace(reading, opening=reading.opening + 1, ahead=b"", ended=False, reason=None)
