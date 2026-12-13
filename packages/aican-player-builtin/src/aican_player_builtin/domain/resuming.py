from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aican_player.track import Track


@dataclass(frozen=True, slots=True, kw_only=True)
class Left:
    track: Track
    at: float


def taken_up(left: Left | None, track: Track) -> float:
    return left.at if left is not None and left.track == track else 0.0
