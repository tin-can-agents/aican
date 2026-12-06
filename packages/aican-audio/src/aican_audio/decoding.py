import math
from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING

import av
from av.audio.resampler import AudioResampler
from av.error import FFmpegError, InvalidDataError

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from av.audio.frame import AudioFrame
    from av.container import InputContainer


def _frames(container: InputContainer) -> Iterator[AudioFrame]:
    decoded = container.decode(audio=0)
    while True:
        try:
            frame = next(decoded)
        except StopIteration:
            return
        except InvalidDataError:
            continue
        frame.pts = None
        yield frame


def _decoded(location: str, rate: int, *, timeout: float | None, options: dict[str, str]) -> Iterator[bytes]:
    resampler = AudioResampler(format="s16", layout="mono", rate=rate)
    with av.open(location, options=options, timeout=timeout) as container:
        for frame in chain(_frames(container), [None]):
            for resampled in resampler.resample(frame):
                yield resampled.to_ndarray().tobytes()


def _readable[U](decoded: Iterator[bytes], unreadable: Callable[[str], U]) -> Iterator[bytes | U]:
    try:
        yield from decoded
    except (FFmpegError, ValueError) as error:
        yield unreadable(str(error))


def decode_audio[U](location: str, rate: int, unreadable: Callable[[str], U]) -> Iterator[bytes | U]:
    return _readable(_decoded(location, rate, timeout=None, options={}), unreadable)


@dataclass(frozen=True, slots=True, kw_only=True)
class StreamDecoder[U]:
    timeout: float
    unreadable: Callable[[str], U]

    def __call__(self, location: str, rate: int, /) -> Iterator[bytes | U]:
        options = {"reconnect": "1", "reconnect_streamed": "1", "reconnect_delay_max": str(math.ceil(self.timeout))}
        return _readable(_decoded(location, rate, timeout=self.timeout, options=options), self.unreadable)
