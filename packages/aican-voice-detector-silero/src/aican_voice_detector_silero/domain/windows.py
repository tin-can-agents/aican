from typing import Final

WINDOW: Final = 512


def whole(samples: int) -> int:
    return samples // WINDOW * WINDOW
