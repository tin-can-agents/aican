from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from aican_audio.decoding import StreamDecoder, decode_audio
from aican_player.track import RATE

if TYPE_CHECKING:
    from collections.abc import Iterator

    from aican_player.track import Track


@dataclass(frozen=True, slots=True, kw_only=True)
class Broken:
    reason: str


def _broken(reason: str, *, track: Track) -> Broken:
    return Broken(reason=reason.replace(track.location, track.shown))


def decoded(track: Track, start: float) -> Iterator[bytes | Broken]:
    broken = partial(_broken, track=track)
    if track.timeout is None:
        return decode_audio(track.location, RATE, broken, start=start)
    return StreamDecoder(timeout=track.timeout, unreadable=broken)(track.location, RATE, start=start)
