import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, override

import anyio
from aican_tool_watch.ports import ToolWatch

from aican_tool_watch_dbus.domain.watch import (
    Activity,
    AllFollowed,
    Followed,
    ReadStatus,
    Watched,
    gone,
    owned,
    plays,
    reads_of,
    signalled,
    told,
    tool_named,
    untold,
    watched_tools,
)

if TYPE_CHECKING:
    from aican_tool_watch.ports import Watching
    from aican_tool_watch.tools import Tool
    from anyio.abc import TaskStatus

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)
class Follower:
    tools: tuple[Watched, ...]
    watching: Watching
    followed: AllFollowed = ()

    def destinations(self) -> tuple[str, ...]:
        return tuple(tool.destination for tool in self.tools)

    def activities(self) -> tuple[Activity, ...]:
        return tuple(dict.fromkeys(tool.activity for tool in self.tools if tool.activity is not None))

    def watches(self, name: str, /) -> bool:
        return tool_named(self.tools, name) is not None

    def owner_changed(self, name: str, owner: str, /, *, fresh: bool) -> tuple[ReadStatus, ...]:
        tool = tool_named(self.tools, name)
        if tool is None:
            return ()
        logger.info("watched tools: %s is %s", name, f"owned by {owner}" if owner else "gone")
        if not owner:
            self.followed = gone(self.followed, name)
            self.watching.left(name)
            return ()
        self.followed = owned(self.followed, tool, name, owner)
        self.watching.appeared(tool.alias, name, declared=name == tool.destination)
        return reads_of(tool, name, fresh=fresh)

    def status_read(self, name: str, status: str, /, *, fresh: bool) -> None:
        read = untold(self.followed, name)
        if read is not None:
            self._tell((read,), status, fresh=fresh)

    def status_changed(self, owner: str, path: str, interface: str, status: str, /) -> None:
        self._tell(signalled(self.followed, owner, path, interface), status, fresh=True)

    def _tell(self, changed: tuple[Followed, ...], status: str, *, fresh: bool) -> None:
        self.followed = told(self.followed, frozenset(each.name for each in changed))
        for each in changed:
            self.watching.played(each.name, active=plays(each, status), fresh=fresh)


class Engine(Protocol):
    async def serve(self, watching: Follower, /, *, task_status: TaskStatus[None]) -> None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusToolWatch(ToolWatch):
    engine: Engine

    @override
    async def serve(
        self,
        tools: tuple[Tool, ...],
        watching: Watching,
        /,
        *,
        task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED,
    ) -> None:
        follower = Follower(tools=watched_tools(tools), watching=watching)
        await self.engine.serve(follower, task_status=task_status)
