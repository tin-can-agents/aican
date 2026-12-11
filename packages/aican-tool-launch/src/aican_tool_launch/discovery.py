from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_tool_launch.ports import ToolLaunchAdapter

GROUP: Final = "aican.tool_launches"


def tool_launch_adapter(name: str, /) -> ToolLaunchAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, ToolLaunchAdapter)


def tool_launch_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
