import io
import wave

import numpy as np

from aican_audio.domain.wav import UnsupportedWidth, encoding_of
from aican_audio.pcm import SAMPLE_BYTES, Samples, from_float, resample


def _to_float(frames: bytes, width: int) -> Samples:
    match encoding_of(width):
        case UnsupportedWidth(width=unsupported):
            message = f"{unsupported}-byte samples are not supported"
            raise ValueError(message)
        case encoding:
            samples = np.frombuffer(frames, dtype=encoding.sample_type).astype(np.float32)
            return (samples - encoding.center) / encoding.full_scale


def read(data: bytes) -> tuple[bytes, int]:
    with wave.open(io.BytesIO(data), "rb") as wav:
        rate, channels, width = wav.getframerate(), wav.getnchannels(), wav.getsampwidth()
        frames = wav.readframes(wav.getnframes())
    return from_float(np.average(_to_float(frames, width).reshape(-1, channels), axis=1)), rate


def decode(data: bytes, rate: int) -> bytes:
    pcm, source_rate = read(data)
    return resample(pcm, from_rate=source_rate, to_rate=rate)


def encode(pcm: bytes, rate: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(SAMPLE_BYTES)
        wav.setframerate(rate)
        wav.writeframes(pcm)
    return buffer.getvalue()
