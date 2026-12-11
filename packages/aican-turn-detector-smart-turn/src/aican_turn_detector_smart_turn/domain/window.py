from typing import Final

RATE: Final = 16000
SECONDS: Final = 8
SIZE: Final = SECONDS * RATE


def missing(samples: int) -> int:
    return max(0, SIZE - samples)
