import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from aican.features.control.abilities.watch_tools.domain.watch import (
    NOTHING_SEEN,
    Activity,
    ReadStatus,
    Watch,
    Watched,
    owner_changed,
    running,
    status_changed,
    status_read,
    watched_name,
)

if TYPE_CHECKING:
    from aican.features.control.domain.running import Running

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)
class ToolWatch:
    tools: tuple[Watched, ...]
    watch: Watch = field(default=NOTHING_SEEN)

    def running(self) -> tuple[Running, ...]:
        return running(self.watch)

    def destinations(self) -> tuple[str, ...]:
        return tuple(tool.destination for tool in self.tools)

    def activities(self) -> tuple[Activity, ...]:
        return tuple(dict.fromkeys(tool.activity for tool in self.tools if tool.activity is not None))

    def watches(self, name: str, /) -> bool:
        return watched_name(self.tools, name)

    def owner_changed(self, name: str, owner: str, /, *, fresh: bool) -> tuple[ReadStatus, ...]:
        self.watch, reads = owner_changed(self.watch, self.tools, name, owner, fresh=fresh)
        logger.info("watched tools: %s is %s", name, f"owned by {owner}" if owner else "gone")
        return reads

    def status_read(self, name: str, status: str, /, *, fresh: bool) -> None:
        self.watch = status_read(self.watch, name, status, fresh=fresh)

    def status_changed(self, owner: str, path: str, interface: str, status: str, /) -> None:
        self.watch = status_changed(self.watch, owner, path, interface, status)
