from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_tool_call.ports import ToolCallAdapter

GROUP: Final = "aican.tool_calls"


def tool_call_adapter(name: str, /) -> ToolCallAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, ToolCallAdapter)


def tool_call_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
