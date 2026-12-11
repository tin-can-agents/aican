from dataclasses import dataclass
from typing import Final

from aican_transport.audio import BLOCK, RATE

STALL_THRESHOLD: Final = 0.1
RECOVERY_WINDOW: Final = 0.2


@dataclass(frozen=True, slots=True, kw_only=True)
class Heard:
    samples: int
    at: float
    frame_number: int
    last: bool

    @property
    def audio(self) -> float:
        return self.samples / RATE

    @property
    def frames(self) -> int:
        return round(self.samples / BLOCK)


@dataclass(frozen=True, slots=True, kw_only=True)
class Stall:
    waited: float
    frames_skipped: int


def skipped(previous: Heard | None, heard: Heard) -> int:
    if previous is None or previous.last:
        return 0
    return max(0, heard.frame_number - previous.frame_number - previous.frames)


def stall(previous: Heard | None, heard: Heard) -> Stall | None:
    if previous is None or previous.last or heard.at - previous.at <= STALL_THRESHOLD:
        return None
    return Stall(waited=round(heard.at - previous.at, 6), frames_skipped=skipped(previous, heard))


@dataclass(frozen=True, slots=True, kw_only=True)
class Recovery:
    since: float
    audio: float

    @property
    def pace(self) -> float:
        return self.audio / RECOVERY_WINDOW


def recovery_after(heard: Heard) -> Recovery:
    return Recovery(since=heard.at, audio=heard.audio)


def recovered(recovery: Recovery, heard: Heard) -> Recovery | None:
    if heard.at - recovery.since >= RECOVERY_WINDOW:
        return None
    return Recovery(since=recovery.since, audio=round(recovery.audio + heard.audio, 6))


@dataclass(frozen=True, slots=True, kw_only=True)
class Following:
    previous: Heard | None
    recovery: Recovery | None


NOTHING_HEARD: Final = Following(previous=None, recovery=None)


@dataclass(frozen=True, slots=True, kw_only=True)
class Step:
    following: Following
    ended: Recovery | None
    stalled: Stall | None
    position: int


def followed(following: Following, heard: Heard, counted: int) -> Step:
    stalled = stall(following.previous, heard)
    recovering = following.recovery
    ongoing = None if recovering is None or stalled else recovered(recovering, heard)
    return Step(
        following=Following(previous=heard, recovery=recovery_after(heard) if stalled else ongoing),
        ended=recovering if ongoing is None else None,
        stalled=stalled,
        position=counted + skipped(following.previous, heard) * BLOCK,
    )
