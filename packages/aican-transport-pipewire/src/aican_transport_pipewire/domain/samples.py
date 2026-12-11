from array import array
from typing import Final

SAMPLE: Final = 4
_SCALE: Final = 2**15
_HIGHEST: Final = 2**15 - 1


def to_pcm(floats: bytes) -> bytes:
    samples = array("f", floats)
    return array("h", (min(max(round(each * _SCALE), -_SCALE), _HIGHEST) for each in samples)).tobytes()


def to_floats(pcm: bytes) -> bytes:
    return array("f", (each / _SCALE for each in array("h", pcm))).tobytes()
