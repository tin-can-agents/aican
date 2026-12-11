from typing import Final

BLOCK: Final = 0.01
SILENT: Final = b"\x00"


def block_samples(rate: int) -> int:
    return round(rate * BLOCK)


def blocks(heard: bytes, reference: bytes, size: int) -> list[tuple[bytes, bytes]]:
    return [(heard[start : start + size], reference[start : start + size]) for start in range(0, len(heard), size)]


def filled(pcm: bytes, size: int) -> bytes:
    return pcm.ljust(size, SILENT)


def milliseconds(seconds: float) -> int:
    return round(seconds * 1000)
