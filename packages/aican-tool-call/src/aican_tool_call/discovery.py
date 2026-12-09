from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_tool_call.ports import ToolCallAdapter

GROUP: Final = "aican.tool_calls"


def tool_call_adapter(name: str, /) -> ToolCallAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, ToolCallAdapter)


def tool_call_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
