from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_tool_description.ports import ToolDescriptionAdapter

GROUP: Final = "aican.tool_descriptions"


def tool_description_adapter(name: str, /) -> ToolDescriptionAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, ToolDescriptionAdapter)


def tool_description_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
