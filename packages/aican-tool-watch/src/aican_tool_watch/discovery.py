from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_tool_watch.ports import ToolWatchAdapter

GROUP: Final = "aican.tool_watches"


def tool_watch_adapter(name: str, /) -> ToolWatchAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, ToolWatchAdapter)


def tool_watch_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
