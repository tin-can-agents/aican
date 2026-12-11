from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from aican.features.control.abilities.watch_tools.domain.watch import (
    NOTHING_SEEN,
    Watch,
    appeared,
    left,
    played,
    running,
)

if TYPE_CHECKING:
    from aican.features.control.domain.running import Running


@dataclass(slots=True)
class ToolWatch:
    watch: Watch = field(default=NOTHING_SEEN)

    def running(self) -> tuple[Running, ...]:
        return running(self.watch)

    def appeared(self, alias: str, name: str, /, *, declared: bool) -> None:
        self.watch = appeared(self.watch, alias, name, declared=declared)

    def left(self, name: str, /) -> None:
        self.watch = left(self.watch, name)

    def played(self, name: str, /, *, active: bool, fresh: bool) -> None:
        self.watch = played(self.watch, name, active=active, fresh=fresh)
