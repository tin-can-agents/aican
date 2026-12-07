from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_assistant.ports import AssistantAdapter

GROUP: Final = "aican.assistants"


def assistant_adapter(name: str, /) -> AssistantAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, AssistantAdapter)


def assistant_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
