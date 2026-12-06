from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


@dataclass(slots=True, kw_only=True)
class Availability:
    ready: Callable[[], None]
    failed: Callable[[str], None]
    up: bool | None = None

    def answered(self) -> None:
        if self.up is not True:
            self.up = True
            self.ready()

    def refused(self, reason: str) -> None:
        if self.up is not False:
            self.up = False
            self.failed(reason)
