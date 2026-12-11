from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_tool_server.ports import ToolServerAdapter

GROUP: Final = "aican.tool_servers"


def tool_server_adapter(name: str, /) -> ToolServerAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, ToolServerAdapter)


def tool_server_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
