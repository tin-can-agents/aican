from functools import partial
from typing import TYPE_CHECKING

from aican_audio.decoding import StreamDecoder, decode_audio
from aican_transport.audio import RATE

from aican.features.speaking.domain.audio import Audio, AudioUnreadable

if TYPE_CHECKING:
    from collections.abc import Iterator

    from aican_audio_source.audio import Address, Track


def _unreadable(reason: str, *, address: Address) -> AudioUnreadable:
    return AudioUnreadable(reason=reason.replace(address.location, address.shown))


def _frames(track: Track) -> Iterator[bytes | AudioUnreadable]:
    unreadable = partial(_unreadable, address=track.address)
    if track.timeout is None:
        return decode_audio(track.address.location, RATE, unreadable)
    return StreamDecoder(timeout=track.timeout, unreadable=unreadable)(track.address.location, RATE)


def audio_of(track: Track) -> Audio:
    return Audio(name=track.label, frames=_frames(track), live=track.live)
