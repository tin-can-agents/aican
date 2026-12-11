from typing import Final

NANOSECONDS: Final = 1_000_000_000


def nanoseconds(seconds: float) -> int:
    return round(seconds * NANOSECONDS)
