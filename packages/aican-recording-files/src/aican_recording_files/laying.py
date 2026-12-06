import itertools
import re
from pathlib import PurePath
from typing import TYPE_CHECKING, Final

from aican_recording.audio import WIDTH

if TYPE_CHECKING:
    from datetime import datetime

    from aican_recording.ports import Take

DAY: Final = re.compile(r"\d{4}-\d{2}-\d{2}")


def longest_gap(take: Take) -> float:
    return max((later.at - earlier.at for earlier, later in itertools.pairwise(take.sounds)), default=0.0)


def _samples(seconds: float, rate: int) -> int:
    return round(seconds * rate) * WIDTH


def laid(take: Take, rate: int, jitter: float) -> bytes:
    def placed(previous: tuple[int, bytes], sound: tuple[float, bytes]) -> tuple[int, bytes]:
        at, pcm = sound
        late = _samples(at - take.start, rate) - previous[0]
        piece = (bytes(late) if late > _samples(jitter, rate) else b"") + pcm
        return previous[0] + len(piece), piece

    sounds = ((sound.at, sound.pcm) for sound in take.sounds)
    return b"".join(piece for _, piece in itertools.accumulate(sounds, placed, initial=(0, b"")))


def file_name(take: Take, started: datetime) -> PurePath:
    return PurePath(
        f"{started:%Y-%m-%d}", f"{started:%H%M%S}.{started.microsecond // 1000:03d}-{take.stream.value}.wav"
    )


def expired(folders: tuple[str, ...], kept: int | None) -> tuple[str, ...]:
    days = sorted(folder for folder in folders if DAY.fullmatch(folder))
    return () if kept is None else tuple(days[: max(0, len(days) - kept)])
