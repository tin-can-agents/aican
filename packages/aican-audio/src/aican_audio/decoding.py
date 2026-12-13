import math
import ssl
from contextlib import suppress
from dataclasses import dataclass
from itertools import chain
from pathlib import Path
from typing import TYPE_CHECKING

import av
from av.audio.resampler import AudioResampler
from av.error import FFmpegError, InvalidDataError

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from av.audio.frame import AudioFrame
    from av.container import InputContainer


def _sought(container: InputContainer, start: float) -> float:
    begins = (container.start_time or 0) / av.time_base
    if start > 0:
        with suppress(FFmpegError):
            container.seek(round((begins + start) * av.time_base))
    return begins + start


def _frames(container: InputContainer, start: float) -> Iterator[AudioFrame]:
    begins = _sought(container, start)
    decoded = container.decode(audio=0)
    while True:
        try:
            frame = next(decoded)
        except StopIteration:
            return
        except InvalidDataError:
            continue
        if start > 0 and frame.time is not None and frame.time < begins:
            continue
        frame.pts = None
        yield frame


def _decoded(
    location: str, rate: int, *, timeout: float | None, options: dict[str, str], start: float
) -> Iterator[bytes]:
    resampler = AudioResampler(format="s16", layout="mono", rate=rate)
    with av.open(location, options=options, timeout=timeout) as container:
        for frame in chain(_frames(container, start), [None]):
            for resampled in resampler.resample(frame):
                yield resampled.to_ndarray().tobytes()


def _readable[U](decoded: Iterator[bytes], unreadable: Callable[[str], U]) -> Iterator[bytes | U]:
    try:
        yield from decoded
    except (FFmpegError, ValueError) as error:
        yield unreadable(str(error))


def decode_audio[U](
    location: str, rate: int, unreadable: Callable[[str], U], *, start: float = 0.0
) -> Iterator[bytes | U]:
    return _readable(_decoded(location, rate, timeout=None, options={}, start=start), unreadable)


def certificates() -> dict[str, str]:
    paths = ssl.get_default_verify_paths()
    known = (paths.cafile, paths.openssl_cafile, "/etc/ssl/certs/ca-certificates.crt")
    found = next((path for path in known if path and Path(path).is_file()), None)
    return {} if found is None else {"ca_file": found}


@dataclass(frozen=True, slots=True, kw_only=True)
class StreamDecoder[U]:
    timeout: float
    unreadable: Callable[[str], U]

    def __call__(self, location: str, rate: int, /, *, start: float = 0.0) -> Iterator[bytes | U]:
        options = {
            "reconnect": "1",
            "reconnect_streamed": "1",
            "reconnect_delay_max": str(math.ceil(self.timeout)),
            **certificates(),
        }
        return _readable(_decoded(location, rate, timeout=self.timeout, options=options, start=start), self.unreadable)
