from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_tool_sound.ports import ToolSoundAdapter

GROUP: Final = "aican.tool_sounds"


def tool_sound_adapter(name: str, /) -> ToolSoundAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, ToolSoundAdapter)


def tool_sound_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
