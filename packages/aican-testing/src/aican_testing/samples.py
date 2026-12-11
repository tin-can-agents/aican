import math
import wave
from array import array
from importlib.resources import files
from io import BytesIO
from typing import Final

RATE: Final = 48_000
WIDTH: Final = 2
PEAK: Final = 8_000
PITCH: Final = 220.0


def tone(seconds: float) -> bytes:
    samples = array(
        "h", (round(PEAK * math.sin(2 * math.pi * PITCH * index / RATE)) for index in range(round(seconds * RATE)))
    )
    return samples.tobytes()


def silence(seconds: float) -> bytes:
    return bytes(round(seconds * RATE) * WIDTH)


def speech() -> bytes:
    recorded = (files("aican_testing") / "resources" / "speech.wav").read_bytes()
    with wave.open(BytesIO(recorded), "rb") as recording:
        return recording.readframes(recording.getnframes())


def chunks(pcm: bytes, seconds: float) -> list[bytes]:
    size = round(seconds * RATE) * WIDTH
    return [pcm[start : start + size] for start in range(0, len(pcm) - size + 1, size)]
