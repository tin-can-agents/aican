from datetime import UTC, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


def wall_clock(clock: Callable[[], float], now: Callable[[], float]) -> Callable[[float], datetime]:
    offset = now() - clock()

    def wall(at: float) -> datetime:
        return datetime.fromtimestamp(at + offset, tz=UTC).astimezone()

    return wall
