from typing import Final

OVERSAMPLING: Final = 4
LOOKAHEAD: Final = 5
RELEASE: Final = 50
PER_SECOND: Final = 1000


def limiting_filters(ceiling: float, rate: int) -> tuple[tuple[str, str], ...]:
    limit = 10 ** (ceiling / 20)
    return (
        ("aresample", str(rate * OVERSAMPLING)),
        ("alimiter", f"limit={limit}:attack={LOOKAHEAD}:release={RELEASE}:level=disabled"),
        ("aresample", str(rate)),
    )


def lookahead(rate: int) -> int:
    return rate * LOOKAHEAD // PER_SECOND


def drained(*, heard: bool, owed: int) -> bool:
    return not heard and owed <= 0


def owed_after(*, heard: bool, owed: int, size: int, delayed: int) -> int:
    return delayed if heard else owed - size
