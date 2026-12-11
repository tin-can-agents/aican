import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import jwt

from aican_transport_livekit.domain.admission import Admission, claims

if TYPE_CHECKING:
    from collections.abc import Callable

ALGORITHM: Final = "HS256"


@dataclass(frozen=True, slots=True, kw_only=True)
class Minter:
    admission: Admission
    secret: str = field(repr=False)
    wall_clock: Callable[[], float] = time.time

    def __call__(self) -> str:
        return jwt.encode(claims(self.admission, int(self.wall_clock())), self.secret, algorithm=ALGORITHM)
