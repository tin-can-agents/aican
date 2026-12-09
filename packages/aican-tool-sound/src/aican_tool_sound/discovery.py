from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_tool_sound.ports import ToolSoundAdapter

GROUP: Final = "aican.tool_sounds"


def tool_sound_adapter(name: str, /) -> ToolSoundAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, ToolSoundAdapter)


def tool_sound_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
