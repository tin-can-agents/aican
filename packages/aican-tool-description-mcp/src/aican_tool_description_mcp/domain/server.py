from typing import TYPE_CHECKING, Final, TypeIs

from aican_tool_description.tools import Server

if TYPE_CHECKING:
    from aican_tool_description.tools import Tool

MCP: Final = "mcp"


def _is_table(value: object) -> TypeIs[dict[str, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def server_of(tool: Tool) -> Server | None:
    declared = tool.declared.get(MCP)
    if not _is_table(declared):
        return None
    command, args = declared.get("command"), declared.get("args")
    if not isinstance(command, str) or not _is_list(args):
        return None
    return Server(command=command, args=tuple(arg for arg in args if isinstance(arg, str)))
