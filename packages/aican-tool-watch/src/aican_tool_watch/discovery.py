from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_tool_watch.ports import ToolWatchAdapter

GROUP: Final = "aican.tool_watches"


def tool_watch_adapter(name: str, /) -> ToolWatchAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, ToolWatchAdapter)


def tool_watch_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
